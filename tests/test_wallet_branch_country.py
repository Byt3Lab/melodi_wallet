import unittest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import base.models
from modules.melodi_wallet.services.wallet_service import WalletService
from modules.melodi_wallet.models.wallet_model import WalletLimitModel


class TestWalletBranchCountry(unittest.TestCase):

    def setUp(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)

    def tearDown(self):
        self.loop.close()

    def test_resolve_country_code(self):
        self.assertEqual(WalletService.resolve_country_code("Cameroun"), "CM")
        self.assertEqual(WalletService.resolve_country_code("France"), "FR")
        self.assertEqual(WalletService.resolve_country_code("CM"), "CM")
        self.assertEqual(WalletService.resolve_country_code("CMR"), "CM")
        self.assertEqual(WalletService.resolve_country_code("FRA"), "FR")
        self.assertEqual(WalletService.resolve_country_code("Côte d'Ivoire"), "CI")
        self.assertEqual(WalletService.resolve_country_code(None), "CM")
        self.assertEqual(WalletService.resolve_country_code(""), "CM")

    def test_create_wallet_inherits_branch_country(self):
        async def run_test():
            session = MagicMock()
            session.flush = AsyncMock()
            session.commit = AsyncMock()

            # Mock branch with France
            branch_mock = MagicMock()
            branch_mock.branch_id = "branch_paris"
            branch_mock.name = "Agence Paris"
            branch_mock.country = "France"
            branch_mock.currency_code = "EUR"
            branch_mock.is_active = True
            branch_mock.city_ref = None

            session.get = AsyncMock(return_value=branch_mock)

            with patch("modules.melodi_wallet.services.wallet_limit_service.WalletLimitService.validate_branch_wallet_limit", new=AsyncMock()):
                with patch("modules.melodi_wallet.services.wallet_limit_service.WalletLimitService.validate_wallet_creation_limit", new=AsyncMock()) as mock_val_limits:
                    with patch("modules.melodi_wallet.repositories.wallet_repository.WalletRepository.get_wallets_by_user", new=AsyncMock(return_value=[])):
                        with patch("modules.melodi_wallet.repositories.wallet_repository.WalletRepository.create_wallet", new=AsyncMock()) as mock_create:
                            mock_created_wallet = MagicMock()
                            mock_created_wallet.country_code = "FR"
                            mock_created_wallet.currency_code = "EUR"
                            mock_create.return_value = mock_created_wallet

                            # We pass country_code="CM" explicitly to simulate the previous bug
                            wallet = await WalletService.create_wallet(
                                session=session,
                                user_id="user_123",
                                branch_id="branch_paris",
                                country_code="CM",  # Should be overridden by branch country!
                                name="Mon Portefeuille Paris"
                            )

                            # Verify that country_code passed to create_wallet repository is FR
                            mock_create.assert_called_once()
                            _, kwargs = mock_create.call_args
                            self.assertEqual(kwargs.get("country_code"), "FR")
                            self.assertEqual(kwargs.get("currency_code"), "EUR")

                            # Verify validation was called with FR
                            mock_val_limits.assert_called_once_with(session, "user_123", "FR")

        self.loop.run_until_complete(run_test())


if __name__ == "__main__":
    unittest.main()
