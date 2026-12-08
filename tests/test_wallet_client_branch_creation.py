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

            # Mock 2 branches: 1 active, 1 inactive
            branch1 = MagicMock()
            branch1.branch_id = "branch_douala"
            branch1.name = "Agence Douala Akwa"
            branch1.code = "DLA-01"
            branch1.currency_code = "XAF"
            branch1.country = "Cameroun"
            branch1.is_active = True

            branch2 = MagicMock()
            branch2.branch_id = "branch_abidjan"
            branch2.name = "Agence Abidjan Plateau"
            branch2.code = "ABJ-01"
            branch2.currency_code = "XOF"
            branch2.country = "Côte d'Ivoire"
            branch2.is_active = True

            # Mock DB result for branches
            res_mock = MagicMock()
            res_mock.scalars.return_value.all.return_value = [branch1, branch2]
            session.execute = AsyncMock(return_value=res_mock)

            # Mock configs: branch1 enabled (max=2), branch2 disabled
            cfg1 = WalletBranchConfigModel(branch_id="branch_douala", is_enabled=True, max_wallets_per_user=2)
            cfg2 = WalletBranchConfigModel(branch_id="branch_abidjan", is_enabled=False, max_wallets_per_user=1)

            with patch("modules.melodi_wallet.repositories.wallet_repository.WalletRepository.get_all_branch_configs", new=AsyncMock(return_value=[cfg1, cfg2])):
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
            branch = MagicMock()
            branch.branch_id = "branch_paris"
            branch.name = "Agence Paris Centre"
            branch.code = "PAR-01"
            branch.currency_code = "EUR"
            branch.country = "France"
            branch.is_active = True

            res_mock = MagicMock()
            res_mock.scalars.return_value.all.return_value = [branch]
            session.execute = AsyncMock(return_value=res_mock)

            cfg = WalletBranchConfigModel(branch_id="branch_paris", is_enabled=True, max_wallets_per_user=1)

            with patch("modules.melodi_wallet.repositories.wallet_repository.WalletRepository.get_all_branch_configs", new=AsyncMock(return_value=[cfg])):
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

            branch_mock = MagicMock()
            branch_mock.branch_id = "branch_dla"
            branch_mock.name = "Agence Douala"
            branch_mock.country = "Cameroun"
            branch_mock.currency_code = "XAF"
            branch_mock.is_active = True
            branch_mock.city_ref = None

            session.get = AsyncMock(return_value=branch_mock)

            with patch("modules.melodi_wallet.services.wallet_limit_service.WalletLimitService.validate_branch_wallet_limit", new=AsyncMock()) as mock_val_branch:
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

                            mock_val_branch.assert_called_once_with(session, "client_001", "branch_dla")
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

