"""Staff Security: a stolen Discord account cannot obtain a new secret."""
import os
import tempfile
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

import bot as BOT


class StaffAccountTakeoverTests(unittest.IsolatedAsyncioTestCase):
    """A Discord account alone must never be enough to get a new staff secret."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = {"members": {}, "role_ids": [], "role_levels": {"700": "Critical"}, "logs": [], "login_attempts": {}}
        for name, value in (("STAFF_SECURITY_PATH", os.path.join(folder.name, "staff.json")),
                            ("staff_security_state", self.state),
                            ("BOT_OWNER_ID", 999),
                            ("sync_staff_channel_visibility_for_user", AsyncMock(return_value=True))):
            patcher = patch.object(BOT, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        BOT.register_staff_member(42, "ORIGINAL", staff_id="S42")

    def interaction(self, user_id):
        interaction = MagicMock()
        interaction.user = MagicMock(id=user_id, roles=[MagicMock(id=700)])
        interaction.response.send_message = AsyncMock()
        interaction.response.defer = AsyncMock()
        interaction.followup.send = AsyncMock()
        return interaction

    async def test_generate_never_replaces_an_existing_secret(self):
        for staff_id in ("S42", "OTHER"):
            interaction = self.interaction(42)
            await BOT.staff_generate_slash.callback(interaction, staff_id)
            self.assertNotIn("```", interaction.response.send_message.await_args.args[0])
        self.assertTrue(BOT.verify_staff_secret(42, "ORIGINAL", "S42"))
        self.assertEqual(self.state["logs"][-1]["reason"], "account_exists")

    async def test_generate_does_not_close_the_real_session(self):
        self.assertTrue(BOT.login_staff_member(42, "ORIGINAL", staff_id="S42"))
        await BOT.staff_generate_slash.callback(self.interaction(42), "S42")
        self.assertTrue(BOT.has_active_staff_session(42))

    async def test_a_new_member_can_still_create_an_account(self):
        interaction = self.interaction(43)
        await BOT.staff_generate_slash.callback(interaction, "S43")
        self.assertIn("```", interaction.response.send_message.await_args.args[0])
        self.assertIn("43", self.state["members"])

    async def test_regenerate_needs_a_session_and_ends_it(self):
        interaction = self.interaction(42)
        await BOT.staff_regenerate_slash.callback(interaction, "S42")
        self.assertNotIn("```", interaction.response.send_message.await_args.args[0])
        self.assertTrue(BOT.verify_staff_secret(42, "ORIGINAL", "S42"))

        self.assertTrue(BOT.login_staff_member(42, "ORIGINAL", staff_id="S42"))
        interaction = self.interaction(42)
        await BOT.staff_regenerate_slash.callback(interaction, "S42")
        self.assertIn("```", interaction.response.send_message.await_args.args[0])
        self.assertFalse(BOT.verify_staff_secret(42, "ORIGINAL", "S42"))
        self.assertFalse(BOT.has_active_staff_session(42))

    async def test_only_the_owner_can_reset_an_account(self):
        target = MagicMock(id=42, mention="<@42>")
        self.assertTrue(BOT.login_staff_member(42, "ORIGINAL", staff_id="S42"))
        await BOT.staff_reset_slash.callback(self.interaction(42), target)
        self.assertIn("42", self.state["members"])

        await BOT.staff_reset_slash.callback(self.interaction(999), target)
        self.assertNotIn("42", self.state["members"])
        self.assertFalse(BOT.has_active_staff_session(42))
        BOT.register_staff_member(42, "NEW", staff_id="S42")
        self.assertTrue(BOT.verify_staff_secret(42, "NEW", "S42"))
        self.assertFalse(BOT.reset_staff_member(12345))


if __name__ == "__main__":
    unittest.main()
