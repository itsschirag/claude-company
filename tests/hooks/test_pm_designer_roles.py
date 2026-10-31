"""ADR-0003: product-manager and designer stay CEO-dispatched draft authors.

These pin the placement that keeps the roles from becoming the lossy layer
FR-ASR-26 deleted: no spawning, not on a tech lead's crew, the owner's words
kept verbatim, and the gates and verdicts left with the CEO.
"""

import json
import os
import re
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
ROLES = ("product-manager", "designer")


def read(*parts):
    with open(os.path.join(REPO_ROOT, *parts)) as f:
        return f.read()


def flat(*parts):
    """Doc text with line wrapping collapsed, so clauses match across lines."""
    return " ".join(read(*parts).split())


def frontmatter(role):
    return read(".claude", "agents", role + ".md").split("---")[1]


class RoleWiring(unittest.TestCase):
    def test_roles_are_routed_in_the_manifest(self):
        roles = json.loads(read("company", "models.json"))["roles"]
        for role in ROLES:
            self.assertEqual(roles.get(role), "opus", role)

    def test_roles_cannot_spawn_agents(self):
        for role in ROLES:
            line = re.search(r"^disallowedTools:(.*)$", frontmatter(role),
                             re.MULTILINE)
            self.assertIsNotNone(line, role)
            self.assertIn("Agent", line.group(1), role)

    def test_tech_lead_crew_is_unchanged(self):
        self.assertIn("tools: Agent(developer, qa-engineer),",
                      read(".claude", "agents", "tech-lead.md"))

    def test_opencode_view_is_generated(self):
        for role in ROLES:
            self.assertIn(
                "GENERATED from .claude/agents/%s.md" % role,
                read(".opencode", "agent", role + ".md"))


class RoleDoctrine(unittest.TestCase):
    def test_pm_keeps_owner_words_and_leaves_the_gate(self):
        text = flat(".claude", "agents", "product-manager.md")
        for clause in ("Owner's request:",
                       "the owner's words win",
                       "The CEO holds the spec-ready gate",
                       "You never talk to the owner"):
            self.assertIn(clause, text)

    def test_designer_advises_and_never_edits_source(self):
        text = flat(".claude", "agents", "designer.md")
        for clause in ("You advise; the CEO judges",
                       "no source, styles, tests",
                       "You never talk to the owner"):
            self.assertIn(clause, text)

    def test_runbook_keeps_the_ceo_accountable(self):
        text = flat("COMPANY.md")
        self.assertNotIn("There is no product-manager role", text)
        for clause in ("the spec-ready gate stays yours",
                       "QA captures; you judge",
                       "ADR-0003"):
            self.assertIn(clause, text)

    def test_decision_is_indexed(self):
        self.assertIn("ADR-0003", read("company", "adr", "README.md"))
        self.assertIn("Next free number: ADR-0004",
                      read("company", "adr", "README.md"))


if __name__ == "__main__":
    unittest.main()
