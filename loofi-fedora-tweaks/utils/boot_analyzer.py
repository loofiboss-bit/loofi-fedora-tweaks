"""
Boot analysis utilities.
Part of v7.5 "Watchtower" update.

Parses systemd-analyze output to help users identify slow boot services.
"""

import logging
import re
import subprocess
from dataclasses import dataclass
from typing import Optional

from core.executor.command_policy import c_locale_env

logger = logging.getLogger(__name__)


def _parse_systemd_duration(text: str) -> Optional[float]:
    """Parse systemd duration expressions such as '1min 2.345s', '452ms', or '15.2s'."""
    if not text:
        return None
    tokens = re.findall(r"(\d+(?:\.\d+)?)\s*(h|min|ms|s)\b", text)
    if not tokens:
        return None
    total = 0.0
    for raw_value, unit in tokens:
        value = float(raw_value)
        if unit == "h":
            total += value * 3600.0
        elif unit == "min":
            total += value * 60.0
        elif unit == "ms":
            total += value / 1000.0
        else:
            total += value
    return total


@dataclass
class ServiceTime:
    """Represents a service's startup time."""

    service: str
    time_seconds: float
    is_slow: bool = False  # >5s considered slow


@dataclass
class BootStats:
    """Overall boot timing statistics."""

    firmware_time: Optional[float] = None
    loader_time: Optional[float] = None
    kernel_time: Optional[float] = None
    userspace_time: Optional[float] = None
    total_time: Optional[float] = None


class BootAnalyzer:
    """
    Analyzes systemd boot performance.

    Parses `systemd-analyze blame` and `systemd-analyze` output
    to provide boot time visualization and optimization suggestions.
    """

    SLOW_THRESHOLD = 5.0  # Seconds - services taking longer are flagged

    @classmethod
    def get_boot_stats(cls) -> BootStats:
        """
        Get overall boot timing statistics.

        Returns:
            BootStats with timing breakdown.
        """
        try:
            result = subprocess.run(
                ["systemd-analyze", "--no-pager"],
                capture_output=True,
                text=True,
                timeout=30,
                env=c_locale_env(),
            )

            if result.returncode != 0:
                return BootStats()

            stats = BootStats()
            output = result.stdout

            # Parse output like:
            # Startup finished in 2.5s (firmware) + 1.2s (loader) + 3.1s (kernel) + 1min 2.2s (userspace) = 1min 9.0s
            stage_pattern = r"((?:\d+(?:\.\d+)?\s*(?:h|min|ms|s)\s*)+)\({stage}\)"
            for field_name, stage in (
                ("firmware_time", "firmware"),
                ("loader_time", "loader"),
                ("kernel_time", "kernel"),
                ("userspace_time", "userspace"),
            ):
                match = re.search(stage_pattern.format(stage=stage), output)
                if match:
                    setattr(stats, field_name, _parse_systemd_duration(match.group(1)))

            total_match = re.search(r"=\s*((?:\d+(?:\.\d+)?\s*(?:h|min|ms|s)\s*)+)", output)
            if total_match:
                stats.total_time = _parse_systemd_duration(total_match.group(1))

            return stats

        except (subprocess.SubprocessError, OSError) as e:
            logger.debug("Failed to get boot stats: %s", e)
            return BootStats()

    @classmethod
    def get_blame_data(cls, limit: int = 30) -> list[ServiceTime]:
        """
        Get list of services ordered by startup time.

        Args:
            limit: Maximum number of services to return.

        Returns:
            List of ServiceTime objects, slowest first.
        """
        try:
            result = subprocess.run(
                ["systemd-analyze", "blame", "--no-pager"],
                capture_output=True,
                text=True,
                timeout=30,
                env=c_locale_env(),
            )

            if result.returncode != 0:
                return []

            services = []

            for line in result.stdout.strip().split("\n")[:limit]:
                line = line.strip()
                if not line:
                    continue

                # Parse lines like "15.234s NetworkManager.service" or "1min 2.345s docker.service"
                match = re.match(r"((?:\d+(?:\.\d+)?(?:h|min|ms|s)\s*)+)\s+(\S.*)$", line)
                if match:
                    time_seconds = _parse_systemd_duration(match.group(1))
                    service = match.group(2).strip()
                    if time_seconds is None:
                        continue

                    services.append(
                        ServiceTime(
                            service=service,
                            time_seconds=time_seconds,
                            is_slow=time_seconds >= cls.SLOW_THRESHOLD,
                        )
                    )

            return services

        except (subprocess.SubprocessError, OSError) as e:
            logger.debug("Failed to get blame data: %s", e)
            return []

    @classmethod
    def get_slow_services(cls, threshold: Optional[float] = None) -> list[ServiceTime]:
        """
        Get services that take longer than threshold to start.

        Args:
            threshold: Seconds threshold (default: SLOW_THRESHOLD)

        Returns:
            List of slow services.
        """
        if threshold is None:
            threshold = cls.SLOW_THRESHOLD

        all_services = cls.get_blame_data(limit=100)
        return [s for s in all_services if s.time_seconds >= threshold]

    @classmethod
    def get_critical_chain(cls) -> str:
        """
        Get the critical chain of services.

        Shows the path of services that determined total boot time.

        Returns:
            Critical chain output as string.
        """
        try:
            result = subprocess.run(
                ["systemd-analyze", "critical-chain", "--no-pager"],
                capture_output=True,
                text=True,
                timeout=30,
                env=c_locale_env(),
            )
            return result.stdout if result.returncode == 0 else ""
        except (subprocess.SubprocessError, OSError) as e:
            logger.debug("Failed to get critical chain: %s", e)
            return ""

    @classmethod
    def get_optimization_suggestions(cls) -> list[str]:
        """
        Generate optimization suggestions based on boot analysis.

        Returns:
            List of suggestion strings.
        """
        suggestions = []
        slow = cls.get_slow_services()
        stats = cls.get_boot_stats()

        if not slow and not stats.total_time:
            return ["Unable to analyze boot - systemd-analyze may not be available."]

        # Check total boot time
        if stats.total_time and stats.total_time > 30:
            suggestions.append(
                f"⚠️ Total boot time is {stats.total_time:.1f}s. "
                "Consider disabling unused services."
            )

        # Flag slow services
        for service in slow[:5]:  # Top 5 slowest
            suggestions.append(
                f"🐢 {service.service} takes {service.time_seconds:.1f}s. "
                "Consider masking if not needed."
            )

        # Check for known problematic services
        problematic = {
            "NetworkManager-wait-online.service": "Usually not needed for desktops",
            "plymouth-quit-wait.service": "Can be disabled if boot screen not needed",
            "dnf-makecache.service": "Can be disabled if you update manually",
        }

        all_services = cls.get_blame_data(limit=100)
        for service in all_services:
            if service.service in problematic:
                suggestions.append(
                    f"💡 {service.service}: {problematic[service.service]}"
                )

        if not suggestions:
            suggestions.append("✅ Boot performance looks good!")

        return suggestions
