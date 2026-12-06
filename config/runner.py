from django.test.runner import DiscoverRunner


class AuthedTestRunner(DiscoverRunner):
    """Makes self.client in every test sign in as an Admin automatically (see users/testing.py)."""

    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        from django.test import testcases
        from users.testing import AuthedClient, patch_api_client
        testcases.SimpleTestCase.client_class = AuthedClient
        testcases.SimpleTestCase.databases = {"default"}   # the tax rates are read from the database, which the migration fills
        patch_api_client()