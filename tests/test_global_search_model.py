"""Tests for the PyQt-free v15 global discovery model."""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "loofi-fedora-tweaks"))

from core.navigation import (  # noqa: E402
    FedoraVariant,
    GlobalSearchModel,
    NavigationContext,
    NavigationMode,
    SearchFilter,
    SearchResultKind,
)


def _traditional_context(*, mode=NavigationMode.STANDARD, **kwargs):
    return NavigationContext(
        mode=mode,
        fedora_variant=FedoraVariant.TRADITIONAL,
        capabilities=frozenset({"fedora", "dnf5"}),
        **kwargs,
    )


class TestGlobalSearchModel(unittest.TestCase):
    def test_primary_page_names_open_the_matching_shell_page_once(self):
        for mode in (NavigationMode.STANDARD, NavigationMode.ADVANCED):
            model = GlobalSearchModel(_traditional_context(mode=mode))
            for label, route_id in (
                ("Overview", "overview"), ("Tweaks", "utility:tune"),
                ("Apps", "utility:install"), ("Updates", "utility:update"),
                ("Health", "utility:fix"), ("Activity", "activity"),
            ):
                with self.subTest(label=label, mode=mode):
                    matching = [result for result in model.all_results() if result.label == label and not result.task_id]
                    self.assertEqual(len(matching), 1)
                    self.assertEqual(matching[0].route_id, route_id)
                    self.assertEqual(model.search(label)[0], matching[0])
            self.assertNotIn("atlas_dashboard", {result.route_id for result in model.all_results()})
            self.assertFalse(any(result.label == "Home" for result in model.all_results()))

    def test_tools_obey_manifest_policy_without_treating_collapse_as_denial(self):
        standard = GlobalSearchModel(_traditional_context())
        self.assertEqual(standard.search("System")[0].route_id, "system_info")
        self.assertEqual(standard.search("Logs")[0].route_id, "diagnostics:watchtower")
        advanced = GlobalSearchModel(_traditional_context(mode=NavigationMode.ADVANCED))
        self.assertEqual(advanced.search("System")[0].route_id, "system_info")
        incompatible = GlobalSearchModel(_traditional_context(mode=NavigationMode.ADVANCED, incompatible_plugin_ids=frozenset({"system_info", "software"})))
        self.assertNotIn("route:system_info", {result.id for result in incompatible.all_results()})
        self.assertNotIn("route:utility:install", {result.id for result in incompatible.all_results()})
        no_core = GlobalSearchModel(_traditional_context(installed_components=frozenset()))
        self.assertFalse(any(result.id == "route:utility:tune" for result in no_core.all_results()))

    def test_legacy_atlas_suggestion_and_status_task_have_truthful_targets(self):
        model = GlobalSearchModel(_traditional_context(), configured_quick_actions=[{"id": "home", "route_id": "atlas"}])
        suggestion = next(result for result in model.all_results() if result.id == "configured-action:home")
        self.assertEqual((suggestion.label, suggestion.route_id), ("Tweaks", "utility:tune"))
        task = next(result for result in model.task_results() if result.task_id == "home:status")
        self.assertEqual((task.destination_label, task.route_id), ("Overview", "overview"))
        self.assertFalse(any(callable(value) for value in suggestion.__dict__.values()))

    def test_combines_routes_settings_and_actions(self):
        model = GlobalSearchModel(
            _traditional_context(),
            configured_quick_actions=[
                {
                    "id": "updates",
                    "label": "Update System",
                    "route_id": "maintenance:updates",
                }
            ]
        )

        kinds = {result.kind for result in model.all_results()}

        self.assertEqual(
            kinds,
            {
                SearchResultKind.ROUTE,
                SearchResultKind.SETTING,
                SearchResultKind.ACTION,
                SearchResultKind.GUIDE,
            },
        )

    def test_standard_mode_does_not_leak_advanced_routes_or_suggestions(self):
        model = GlobalSearchModel(
            _traditional_context(),
            configured_quick_actions=[
                {"id": "gaming", "label": "Gaming Mode", "route_id": "gaming"}
            ],
        )

        route_ids = {result.route_id for result in model.all_results()}

        self.assertNotIn("gaming", route_ids)
        self.assertNotIn("settings:advanced", route_ids)

    def test_missing_specialist_component_removes_results_and_pins_do_not_bypass(self):
        context = NavigationContext(
            mode=NavigationMode.ADVANCED,
            installed_components=frozenset({"core"}),
            favorite_route_ids=frozenset({"gaming"}),
        )

        results = GlobalSearchModel(context).all_results()

        self.assertNotIn("gaming", {result.route_id for result in results})

    def test_atomic_context_hides_traditional_only_cache_action(self):
        context = NavigationContext(
            fedora_variant=FedoraVariant.ATOMIC,
            capabilities=frozenset({"rpm-ostree"}),
        )

        results = GlobalSearchModel(context).all_results(SearchFilter.ACTIONS)

        self.assertNotIn("dnf-clean-all", {result.action_id for result in results})
        self.assertIn("fstrim-all", {result.action_id for result in results})

    def test_everyday_terms_find_guides_as_navigation_results(self):
        model = GlobalSearchModel(_traditional_context())
        searches = {
            "battery": "solve-a-problem",
            "choose apps": "choose-and-manage-apps",
            "free space": "maintain-your-system",
        }
        for query, guide_id in searches.items():
            with self.subTest(query=query):
                matching = [result for result in model.search(query) if result.guide_id == guide_id]
                self.assertTrue(matching)
                self.assertTrue(all(result.route_id == "overview" for result in matching))
                self.assertFalse(any(callable(value) for result in matching for value in result.__dict__.values()))

    def test_guides_do_not_enter_the_action_only_search(self):
        results = GlobalSearchModel(_traditional_context()).all_results(SearchFilter.ACTIONS)
        self.assertFalse(any(result.kind is SearchResultKind.GUIDE for result in results))

    def test_action_filter_contains_only_navigation_descriptors(self):
        results = GlobalSearchModel(_traditional_context()).all_results(SearchFilter.ACTIONS)

        self.assertTrue(results)
        self.assertTrue(
            all(result.kind is SearchResultKind.ACTION for result in results)
        )
        self.assertFalse(any(callable(value) for result in results for value in result.__dict__.values()))

    def test_action_center_results_only_target_action_center(self):
        results = [
            result
            for result in GlobalSearchModel(_traditional_context()).all_results(SearchFilter.ACTIONS)
            if result.action_id is not None
        ]

        action_ids = {result.action_id for result in results}
        self.assertTrue(
            {"dnf-clean-all", "restart-failed-service", "fstrim-all"}.issubset(
                action_ids
            )
        )
        self.assertIn("update-fedora-system", action_ids)
        self.assertIn("update-flatpaks", action_ids)
        self.assertIn("update-firmware", action_ids)
        self.assertEqual(
            {result.route_id for result in results},
            {"maintenance:action-center"},
        )
        restart = next(
            result
            for result in results
            if result.action_id == "restart-failed-service"
        )
        self.assertEqual(restart.risk, "medium")

    def test_task_words_are_order_independent_and_use_catalog_actions(self):
        model = GlobalSearchModel(_traditional_context())

        free_space = {
            result.action_id
            for result in model.search("space free disk", search_filter=SearchFilter.ACTIONS)
        }
        updates = {
            result.action_id
            for result in model.search("updates", search_filter=SearchFilter.ACTIONS)
        }
        slow = {
            result.action_id
            for result in model.search("system slow", search_filter=SearchFilter.ACTIONS)
        }

        self.assertIn("fstrim-all", free_space)
        self.assertIn("update-fedora-system", updates)
        self.assertIn("restart-failed-service", slow)

    def test_configured_quick_actions_become_ranked_suggestions(self):
        model = GlobalSearchModel(
            _traditional_context(),
            configured_quick_actions=[
                {
                    "id": "updates",
                    "label": "Update System",
                    "target_tab": "Updates",
                }
            ]
        )

        results = model.search("", search_filter=SearchFilter.ACTIONS)

        self.assertTrue(results[0].suggested)
        self.assertEqual(results[0].route_id, "maintenance:updates")

    def test_favorites_are_ranked_as_pins_without_bypassing_policy(self):
        model = GlobalSearchModel(
            _traditional_context(favorite_route_ids=frozenset({"network:dns"}))
        )

        results = model.search("dns")

        self.assertTrue(results[0].pinned)
        self.assertEqual(results[0].route_id, "network:dns")

    def test_search_is_deterministic_and_limit_is_enforced(self):
        model = GlobalSearchModel(_traditional_context())

        first = model.search("system", limit=5)
        second = model.search("system", limit=5)

        self.assertEqual(first, second)
        self.assertLessEqual(len(first), 5)

    def test_goal_search_exposes_canonical_v29_tasks_without_callbacks(self):
        model = GlobalSearchModel(_traditional_context())

        results = model.search("flatpak install")

        task = next(result for result in results if result.task_id == "install:flatpaks")
        self.assertEqual(task.route_id, "install")
        self.assertEqual(task.destination_id, "install")
        self.assertFalse(task.manual_only)
        self.assertFalse(any(callable(value) for value in task.__dict__.values()))

    def test_tweak_search_is_platform_scoped_and_navigation_only(self):
        kde = GlobalSearchModel(NavigationContext(fedora_variant=FedoraVariant.TRADITIONAL, capabilities=frozenset({"fedora", "dnf5", "desktop:kde"})))
        gnome = GlobalSearchModel(NavigationContext(fedora_variant=FedoraVariant.TRADITIONAL, capabilities=frozenset({"fedora", "dnf5", "desktop:gnome"})))
        kde_animation = next(result for result in kde.search("animation") if result.tweak_id == "kde-animation")
        dolphin = next(result for result in kde.search("Dolphin") if result.tweak_id)
        cursor = next(result for result in kde.search("cursor") if result.tweak_id)
        self.assertEqual(kde_animation.route_id, "tune")
        self.assertEqual(kde_animation.kind, SearchResultKind.SETTING)
        self.assertTrue(dolphin.tweak_id.startswith("kde-dolphin-"))
        self.assertIn(cursor.tweak_id, {"kde-cursor-theme", "kde-cursor-size"})
        self.assertTrue({"kde-cursor-theme", "kde-cursor-size"}.issubset({result.tweak_id for result in kde.search("cursor")}))
        self.assertFalse(any(result.tweak_id in {"kde-cursor-theme", "kde-cursor-size"} for result in gnome.search("cursor")))
        self.assertTrue(any(result.tweak_id == "gnome-animations" for result in gnome.search("animation")))
        self.assertFalse(any(result.tweak_id and result.tweak_id.startswith("gnome-") for result in kde.search("animation")))

    def test_hardware_problem_aliases_route_to_exact_health_profiles(self):
        model = GlobalSearchModel(_traditional_context())
        for query, profile_id in (
            ("charging", "battery_problem"),
            ("docking", "display_problem"),
            ("touchpad", "input_problem"),
            ("print queue", "printer_problem"),
            ("internet", "network_problem"),
            ("app launch", "application_failed"),
        ):
            with self.subTest(query=query):
                results = [result for result in model.search(query) if result.symptom_profile_id == profile_id]
                self.assertEqual(len(results), 1)
                self.assertEqual(results[0].route_id, "fix")


class NaturalLanguageSearchTests(unittest.TestCase):
    def test_phrase_targets_are_specific_and_read_only(self):
        context = NavigationContext(capabilities=frozenset({"fedora", "desktop:kde", "dnf5"}))
        search = GlobalSearchModel(context)
        examples = {
            "How do I open folders with one click?": "tweak:kde-single-click",
            "Turn off single click": "tweak:kde-single-click",
            "reverse trackpad scrolling": "tweak:kde-touchpad-natural-scroll",
            "Why is my battery draining?": "symptom:battery_problem",
            "Why is my laptop running slowly?": "symptom:system_slow",
            "How do I free up disk space?": "symptom:storage_pressure",
        }
        for phrase, target in examples.items():
            with self.subTest(phrase=phrase):
                hit = search.search(phrase)[0]
                self.assertEqual(hit.id, target)
                self.assertIsNone(hit.action_id)
                self.assertEqual(search.search(phrase, limit=1), (hit,))

    def test_paraphrases_stay_in_scope(self):
        search = GlobalSearchModel(NavigationContext(capabilities=frozenset({"desktop:gnome"})))
        self.assertEqual(search.search("open files with one click")[0].tweak_id, "gnome-files-click-policy")
        self.assertFalse(any(row.tweak_id for row in search.search("one click", search_filter=SearchFilter.ACTIONS)))
        self.assertFalse(search.search("a totally unrelated nonsensephrase"))


if __name__ == "__main__":
    unittest.main()
