from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from . import rag
from .serializers import QuestionSerializer


class AssistantThrottle(UserRateThrottle):
    """Protège le quota Groq : un compte ne peut pas envoyer des questions en boucle."""
    scope = 'assistant'
    rate = '10/min'


class AskView(APIView):
    """Répond à une question sur les congés. Accessible à tous les rôles connectés."""
    permission_classes = [IsAuthenticated]
    throttle_classes = [AssistantThrottle]

    def post(self, request):
        serializer = QuestionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            # Seule la question est transmise : aucune donnée de request.user.
            return Response(rag.repondre(serializer.validated_data['question']))
        except rag.ErreurAssistant as e:
            return Response({'detail': e.message, 'code': e.code}, status=e.statut)
