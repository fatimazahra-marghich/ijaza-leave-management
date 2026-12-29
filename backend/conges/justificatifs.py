"""Contrôle des justificatifs (données de santé et d'état civil)."""
from rest_framework import serializers

TAILLE_MAX_MO = 5


def type_reel(fichier):
    """Type MIME lu dans les premiers octets : l'extension peut être mensongère."""
    fichier.seek(0)
    debut = fichier.read(12)
    fichier.seek(0)
    if debut.startswith(b'%PDF-'):
        return 'application/pdf'
    if debut.startswith(b'\xff\xd8\xff'):
        return 'image/jpeg'
    if debut.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'image/png'
    if debut[:4] == b'RIFF' and debut[8:12] == b'WEBP':
        return 'image/webp'
    return None


EXTENSIONS = {
    'application/pdf': ('pdf',),
    'image/jpeg': ('jpg', 'jpeg'),
    'image/png': ('png',),
    'image/webp': ('webp',),
}


def valider_justificatif(fichier):
    if fichier.size > TAILLE_MAX_MO * 1024 * 1024:
        raise serializers.ValidationError(f"Le fichier ne doit pas dépasser {TAILLE_MAX_MO} Mo.")
    extension = fichier.name.rsplit('.', 1)[-1].lower() if '.' in fichier.name else ''
    if extension not in EXTENSIONS.get(type_reel(fichier), ()):
        raise serializers.ValidationError(
            "Format non accepté : envoyez un vrai fichier PDF, JPG, PNG ou WEBP.")
    return fichier
