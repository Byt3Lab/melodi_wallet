import unittest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import base.models
from modules.melodi_wallet.services.wallet_service import WalletService
from modules.melodi_wallet.models.wallet_model import WalletBranchConfigModel


class TestWalletClientBranchCreation(unittest.TestCase):

    def setUp(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)

    def tearDown(self):
        self.loop.close()

    def test_get_authorized_branches(self):
        async def run_test():
            session = MagicMock()
            session.flush = AsyncMock()

            branch1 = {
                "branch_id": "branch_douala",
                "name": "Agence Douala Akwa",
                "code": "DLA-01",
                "currency_code": "XAF",
                "country": "Cameroun",
                "is_active": True,
            }
            branch2 = {
                "branch_id": "branch_abidjan",
                "name": "Agence Abidjan Plateau",
                "code": "ABJ-01",
                "currency_code": "XOF",
                "country": "Côte d'Ivoire",
                "is_active": True,
            }

            # Mock configs: branch1 enabled (max=2), branch2 disabled
            cfg1 = WalletBranchConfigModel(branch_id="branch_douala", is_enabled=True, max_wallets_per_user=2)
            cfg2 = WalletBranchConfigModel(branch_id="branch_abidjan", is_enabled=False, max_wallets_per_user=1)

            with (
                patch("modules.melodi_wallet.services.branch_client.list_active_branches", new=AsyncMock(return_value=[branch1, branch2])),
                patch("modules.melodi_wallet.repositories.wallet_repository.WalletRepository.get_all_branch_configs", new=AsyncMock(return_value=[cfg1, cfg2])),
            ):
                with patch("modules.melodi_wallet.repositories.wallet_repository.WalletRepository.count_user_wallets_in_branch", new=AsyncMock(return_value=1)) as mock_count:
                    branches = await WalletService.get_authorized_branches(session, user_id="user_test_42")

                    # branch_abidjan is disabled, so only branch_douala should be returned
                    self.assertEqual(len(branches), 1)
                    b = branches[0]
                    self.assertEqual(b["branch_id"], "branch_douala")
                    self.assertEqual(b["name"], "Agence Douala Akwa")
                    self.assertEqual(b["currency_code"], "XAF")
                    self.assertEqual(b["country_code"], "CM")
                    self.assertEqual(b["max_wallets_per_user"], 2)
                    self.assertEqual(b["user_wallets_count"], 1)
                    self.assertTrue(b["can_create"])

                    mock_count.assert_called_once_with(session, "user_test_42", "branch_douala")

        self.loop.run_until_complete(run_test())

    def test_get_authorized_branches_quota_reached(self):
        async def run_test():
            session = MagicMock()
            branch = {
                "branch_id": "branch_paris",
                "name": "Agence Paris Centre",
                "code": "PAR-01",
                "currency_code": "EUR",
                "country": "France",
                "is_active": True,
            }

            cfg = WalletBranchConfigModel(branch_id="branch_paris", is_enabled=True, max_wallets_per_user=1)

            with (
                patch("modules.melodi_wallet.services.branch_client.list_active_branches", new=AsyncMock(return_value=[branch])),
                patch("modules.melodi_wallet.repositories.wallet_repository.WalletRepository.get_all_branch_configs", new=AsyncMock(return_value=[cfg])),
            ):
                with patch("modules.melodi_wallet.repositories.wallet_repository.WalletRepository.count_user_wallets_in_branch", new=AsyncMock(return_value=1)):
                    branches = await WalletService.get_authorized_branches(session, user_id="user_full")
                    self.assertEqual(len(branches), 1)
                    self.assertEqual(branches[0]["user_wallets_count"], 1)
                    self.assertFalse(branches[0]["can_create"])

        self.loop.run_until_complete(run_test())

    def test_create_wallet_with_authorized_branch(self):
        async def run_test():
            session = MagicMock()
            session.flush = AsyncMock()
            session.commit = AsyncMock()

            branch_data = {
                "branch_id": "branch_dla",
                "name": "Agence Douala",
                "country": "Cameroun",
                "currency_code": "XAF",
                "is_active": True,
            }

            with (
                patch("modules.melodi_wallet.services.branch_client.get_branch", new=AsyncMock(return_value=branch_data)),
                patch("modules.melodi_wallet.services.wallet_limit_service.WalletLimitService.validate_branch_wallet_limit", new=AsyncMock()) as mock_val_branch,
            ):
                with patch("modules.melodi_wallet.services.wallet_limit_service.WalletLimitService.validate_wallet_creation_limit", new=AsyncMock()):
                    with patch("modules.melodi_wallet.repositories.wallet_repository.WalletRepository.get_wallets_by_user", new=AsyncMock(return_value=[])):
                        with patch("modules.melodi_wallet.repositories.wallet_repository.WalletRepository.create_wallet", new=AsyncMock()) as mock_create:
                            mock_w = MagicMock()
                            mock_w.id = 10
                            mock_w.branch_id = "branch_dla"
                            mock_w.currency_code = "XAF"
                            mock_w.country_code = "CM"
                            mock_w.name = "Mon Portefeuille Client"
                            mock_create.return_value = mock_w

                            wallet = await WalletService.create_wallet(
                                session=session,
                                user_id="client_001",
                                branch_id="branch_dla",
                                name="Mon Portefeuille Client"
                            )

                            mock_val_branch.assert_called_once_with(session, "client_001", "branch_dla", app=None)
                            mock_create.assert_called_once()
                            _, kwargs = mock_create.call_args
                            self.assertEqual(kwargs.get("branch_id"), "branch_dla")
                            self.assertEqual(kwargs.get("currency_code"), "XAF")
                            self.assertEqual(kwargs.get("country_code"), "CM")
                            self.assertEqual(wallet.id, 10)

        self.loop.run_until_complete(run_test())

    def test_action_get_authorized_branches_via_module(self):
        async def run_test():
            from modules.melodi_wallet.module import module as wallet_module

            mock_branches = [
                {"branch_id": "b1", "name": "Agence 1", "currency_code": "XAF", "can_create": True}
            ]

            session = MagicMock()
            session_cm = AsyncMock()
            session_cm.__aenter__.return_value = session
            session_cm.__aexit__.return_value = None

            wallet_module.app = MagicMock()
            wallet_module.app.db.get_session.return_value = session_cm

            with patch("modules.melodi_wallet.services.wallet_service.WalletService.get_authorized_branches", new=AsyncMock(return_value=mock_branches)):
                res = await wallet_module.action_get_authorized_branches({"user_id": "test_user"})
                self.assertEqual(res.get("status"), "success")
                self.assertEqual(len(res.get("branches", [])), 1)
                self.assertEqual(res["branches"][0]["branch_id"], "b1")

        self.loop.run_until_complete(run_test())


if __name__ == "__main__":
    unittest.main()

