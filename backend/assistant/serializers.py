from rest_framework import serializers


class QuestionSerializer(serializers.Serializer):
    question = serializers.CharField(
        min_length=3,
        max_length=500,
        error_messages={
            'required': 'Veuillez saisir une question.',
            'blank': 'Veuillez saisir une question.',
            'min_length': 'La question doit contenir au moins 3 caractères.',
            'max_length': 'La question ne doit pas dépasser 500 caractères.',
        },
    )
