import hashlib

from rest_framework.throttling import SimpleRateThrottle


class LoginThrottle(SimpleRateThrottle):
    """Limite les essais de mot de passe, par compte et par adresse IP.

    La clé contient l'email : des collègues derrière la même adresse IP ne se bloquent pas.
    """
    scope = 'login'
    rate = '10/min'

    def get_cache_key(self, request, view):
        email = str(request.data.get('email', '')).strip().lower()
        compte = hashlib.sha256(email.encode()).hexdigest()
        return self.cache_format % {
            'scope': self.scope, 'ident': f"{self.get_ident(request)}-{compte}"}
