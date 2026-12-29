import traceback
import unicodedata
from datetime import datetime, date
from rest_framework import viewsets, permissions, status
from rest_framework.decorators import action
from rest_framework.exceptions import MethodNotAllowed, PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework_simplejwt.authentication import JWTAuthentication
from django.db import models, transaction
from django.http import FileResponse, Http404

from .permissions import (
    IsAdminUserRole, IsRHUserRole, IsAdminOrReadOnly, IsChefRHOrReadOnly, est_chef_rh as a_droits_rh
)
from .models import TypeConge, SoldeConge, JourFerie, DemandeConge, EtapeValidation, CorrectionSolde
from .serializers import (
    TypeCongeSerializer, SoldeCongeSerializer, 
    JourFerieSerializer, DemandeCongeSerializer, EtapeValidationSerializer,
    CorrectionSoldeSerializer
)
from .justificatifs import type_reel
from .utils import calculer_jours_ouvrables


def nettoyer_chaine(texte):
    """ Supprime les accents et nettoie la chaîne pour une comparaison infaillible """
    if not texte:
        return ""
    texte_sans_accent = ''.join(
        c for c in unicodedata.normalize('NFD', str(texte)) 
        if unicodedata.category(c) != 'Mn'
    )
    return texte_sans_accent.lower().strip()


# ⚙️ GESTION DES TYPES DE CONGÉS
class TypeCongeViewSet(viewsets.ModelViewSet):
    queryset = TypeConge.objects.all()
    serializer_class = TypeCongeSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrReadOnly]


# 🏢 RESERVÉ AU RH GENERAL, ADMIN & CHEFS DE SERVICE
class SoldeCongeViewSet(viewsets.ModelViewSet):
    serializer_class = SoldeCongeSerializer
    permission_classes = [IsChefRHOrReadOnly]

    def get_queryset(self):
        user = self.request.user
        role = str(getattr(user, 'role', '')).upper().strip()
        service_user = getattr(user, 'service', None)
        code_service = str(getattr(service_user, 'code', '') or '').upper().strip()

        # Seul le Chef RH / Admin a la vue sur tous les soldes
        est_chef_rh = (
            getattr(user, 'est_rh_general', False)
            or user.is_superuser
            or role in ['ADMIN', 'SUPERADMIN']
            or (role in ['CHEF_SERVICE', 'CHEF'] and 'RH' in code_service)
        )

        if est_chef_rh:
            return SoldeConge.objects.all()

        if role in ['CHEF_SERVICE', 'CHEF']:
            if service_user:
                return SoldeConge.objects.filter(utilisateur__service=service_user)
            return SoldeConge.objects.filter(utilisateur=user)

        return SoldeConge.objects.filter(utilisateur=user)


# ⚙️ GESTION DES JOURS FÉRIÉS
class JourFerieViewSet(viewsets.ModelViewSet):
    queryset = JourFerie.objects.all()
    serializer_class = JourFerieSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrReadOnly]


# 🏢 GESTION DES DEMANDES DE CONGÉ
class DemandeCongeViewSet(viewsets.ModelViewSet):
    serializer_class = DemandeCongeSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        role = str(getattr(user, 'role', '')).upper().strip()

        if not user.is_authenticated:
            return DemandeConge.objects.none()

        service_user = getattr(user, 'service', None)
        code_service = str(getattr(service_user, 'code', '') or '').upper().strip()

        # Vérification si l'utilisateur est le CHEF RH GÉNÉRAL / ADMIN
        est_chef_rh = (
            getattr(user, 'est_rh_general', False)
            or user.is_superuser
            or role in ['ADMIN', 'SUPERADMIN']
            or (role in ['CHEF_SERVICE', 'CHEF'] and 'RH' in code_service)
            or (hasattr(user, 'service_dirige') and user.service_dirige and 'RH' in code_service)
        )

        # 1. Chef RH Général & Administrateurs : Visibilité GLOBALE
        if est_chef_rh:
            return DemandeConge.objects.all().order_by('-created_at')

        # 2. Chefs de Service Non-RH : Voient les demandes de leur service + les leurs
        if role in ['CHEF_SERVICE', 'CHEF']:
            if service_user:
                return DemandeConge.objects.filter(
                    models.Q(utilisateur__service=service_user) | models.Q(utilisateur=user)
                ).order_by('-created_at')
            return DemandeConge.objects.filter(utilisateur=user).order_by('-created_at')

        # 3. Agent Standard & Agent RH Simple : ne voient QUE leurs propres demandes
        return DemandeConge.objects.filter(utilisateur=user).order_by('-created_at')

    def update(self, request, *args, **kwargs):
        # Une demande déposée ne se modifie pas : on l'annule puis on en dépose une autre.
        # Sinon on pourrait changer les dates d'un congé déjà validé.
        raise MethodNotAllowed(request.method)

    def destroy(self, request, *args, **kwargs):
        # L'annulation (action « annuler ») garde l'historique et restitue le solde.
        raise MethodNotAllowed(request.method)

    @action(detail=True, methods=['get'])
    def justificatif(self, request, pk=None):
        """Envoie le justificatif aux seules personnes qui peuvent voir la demande."""
        demande = self.get_object()   # 404 si la demande n'est pas visible (voir get_queryset)
        if not demande.piece_jointe:
            raise Http404
        try:
            fichier = demande.piece_jointe.open('rb')
        except FileNotFoundError:
            raise Http404
        type_mime = type_reel(fichier)
        reponse = FileResponse(
            fichier,
            content_type=type_mime or 'application/octet-stream',
            as_attachment=type_mime is None,   # type inconnu : jamais affiché dans le navigateur
            filename=f"justificatif-{demande.id}.{demande.piece_jointe.name.rsplit('.', 1)[-1]}",
        )
        reponse['X-Content-Type-Options'] = 'nosniff'
        reponse['Cache-Control'] = 'private, no-store'
        return reponse

    @action(detail=False, methods=['get'], url_path='mes-demandes')
    def mes_demandes(self, request):
        """Retourne UNIQUEMENT les demandes de l'utilisateur connecté."""
        demandes = DemandeConge.objects.filter(utilisateur=request.user).order_by('-created_at')
        serializer = self.get_serializer(demandes, many=True)
        return Response(serializer.data)

    def perform_create(self, serializer):
        user = self.request.user
        role = str(getattr(user, 'role', '')).upper().strip()
        
        type_conge = serializer.validated_data.get('type_conge')
        date_debut = serializer.validated_data.get('date_debut')
        date_fin = serializer.validated_data.get('date_fin')
        motif_saisi = serializer.validated_data.get('motif', '') or ''
        
        # Nettoyage normalisé sans accents
        libelle_sans_accent = nettoyer_chaine(getattr(type_conge, 'libelle', ''))
        code_sans_accent = nettoyer_chaine(getattr(type_conge, 'code', ''))
        type_id = getattr(type_conge, 'id', None)

        # 1. Calcul des jours
        nb_jours_reels = calculer_jours_ouvrables(date_debut, date_fin, type_conge=type_conge)
        
        # 2. Détection robuste par ID, Libellé ou Code
        est_maladie = type_id == 4 or 'maladie' in libelle_sans_accent or 'maladie' in code_sans_accent
        est_maternite = type_id == 5 or 'maternite' in libelle_sans_accent or 'maternite' in code_sans_accent
        est_paternite = type_id == 6 or 'paternite' in libelle_sans_accent or 'naissance' in libelle_sans_accent or 'paternite' in code_sans_accent
        est_pelerinage = type_id == 2 or 'pelerinage' in libelle_sans_accent or 'hajj' in libelle_sans_accent or 'hajj' in code_sans_accent

        # Service de l'utilisateur
        service_obj = getattr(user, 'service', None)
        service_details_obj = getattr(user, 'service_details', None)
        code_service = str(
            getattr(service_obj, 'code', '') or 
            getattr(service_details_obj, 'code', '') or 
            getattr(user, 'service_nom', '') or ''
        ).upper().strip()

        est_du_service_rh = ('RH' in code_service or 'RESSOURCES' in code_service or 'RH' in role)

        est_chef_rh = (
            getattr(user, 'est_rh_general', False)
            or user.is_superuser
            or role in ['ADMIN', 'SUPERADMIN']
            or (role in ['CHEF_SERVICE', 'CHEF'] and est_du_service_rh)
        )

        est_chef_normal = role in ['CHEF_SERVICE', 'CHEF'] and not est_chef_rh

        # 3. Affectation du statut initial
        # A. Congés civils / statutaires -> VALIDATION AUTOMATIQUE
        if est_maternite or est_paternite or est_pelerinage:
            statut_depart = 'VALIDEE'

        # B. Congé Maladie
        elif est_maladie:
            if nb_jours_reels > 4:
                statut_depart = 'EN_ATTENTE_SANTE'
                tag_contre_visite = "[CONTRE-VISITE MÉDICALE REQUISE]"
                if tag_contre_visite not in motif_saisi:
                    motif_saisi = f"{motif_saisi} {tag_contre_visite}".strip()
            else:
                statut_depart = 'VALIDEE'

        # C. Chef RH / Admin
        elif est_chef_rh:
            statut_depart = 'VALIDEE'

        # D. Chef de service
        elif est_chef_normal or est_du_service_rh:
            statut_depart = 'EN_ATTENTE_RH'

        # E. Agent standard
        else:
            statut_depart = 'EN_ATTENTE_CHEF'

        # 4. Sauvegarde
        demande = serializer.save(
            utilisateur=user,
            nombre_jours=nb_jours_reels,
            statut=statut_depart,
            motif=motif_saisi
        )

        # 5. Drapeaux & Soldes
        if est_pelerinage and hasattr(user, 'pelerinage_utilise'):
            user.pelerinage_utilise = True
            user.save()

        est_annuel = type_id == 1 or 'annuel' in libelle_sans_accent or 'administratif' in libelle_sans_accent
        if statut_depart == 'VALIDEE' and est_annuel:
            annee_actuelle = date_debut.year
            solde, _ = SoldeConge.objects.get_or_create(
                utilisateur=user,
                annee=annee_actuelle,
                defaults={'droits_acquis': 22.0, 'jours_reportes': 0.0, 'jours_consommes': 0.0}
            )
            solde.jours_consommes = float(solde.jours_consommes) + float(nb_jours_reels)
            solde.save()

    @action(detail=True, methods=['post', 'patch', 'put'])
    def valider(self, request, pk=None):
        try:
            demande = self.get_object()
            user = request.user
            commentaire = request.data.get('commentaire') or ''
            role = str(getattr(user, 'role', '')).upper().strip()
            code_service = str(getattr(getattr(user, 'service', None), 'code', '') or '').upper()

            est_chef_rh = (
                getattr(user, 'est_rh_general', False)
                or user.is_superuser
                or role in ['ADMIN', 'SUPERADMIN']
                or (role in ['CHEF_SERVICE', 'CHEF'] and 'RH' in code_service)
            )

            # CAS 1 : Validation N1 par le Chef de Service (Non-RH)
            if demande.statut == 'EN_ATTENTE_CHEF' and role in ['CHEF_SERVICE', 'CHEF']:
                demande.statut = 'EN_ATTENTE_RH'
                demande.save()

                EtapeValidation.objects.create(
                    demande=demande,
                    validateur=user,
                    role_validateur='CHEF_SERVICE',
                    decision='ACCORDE',
                    commentaire=commentaire
                )
                return Response({'status': 'Validation N1 effectuée. Transmise au RH.'}, status=status.HTTP_200_OK)

            # CAS 2 : Validation Finale N2
            elif demande.statut in ['EN_ATTENTE_RH', 'EN_ATTENTE_SANTE'] and est_chef_rh:
                demande.statut = 'VALIDEE'

                libelle_clean = nettoyer_chaine(getattr(demande.type_conge, 'libelle', ''))
                code_clean = nettoyer_chaine(getattr(demande.type_conge, 'code', ''))
                type_id = getattr(demande.type_conge, 'id', None)

                if type_id == 1 or 'annuel' in libelle_clean or 'administratif' in libelle_clean:
                    annee_actuelle = demande.date_debut.year if demande.date_debut else datetime.now().year
                    solde, _ = SoldeConge.objects.get_or_create(
                        utilisateur=demande.utilisateur,
                        annee=annee_actuelle,
                        defaults={'droits_acquis': 22.0, 'jours_reportes': 0.0, 'jours_consommes': 0.0}
                    )
                    solde.jours_consommes = float(solde.jours_consommes) + float(demande.nombre_jours)
                    solde.save()

                elif type_id == 2 or 'pelerinage' in libelle_clean or 'hajj' in libelle_clean:
                    agent = demande.utilisateur
                    if hasattr(agent, 'pelerinage_utilise'):
                        agent.pelerinage_utilise = True
                        agent.save()

                demande.save()

                EtapeValidation.objects.create(
                    demande=demande,
                    validateur=user,
                    role_validateur='RH_GENERAL',
                    decision='ACCORDE',
                    commentaire=commentaire
                )

                return Response({'status': 'Demande validée définitivement par le RH Général'}, status=status.HTTP_200_OK)

            return Response({'error': 'Seul le Chef RH Général peut effectuer la validation finale.'}, status=status.HTTP_403_FORBIDDEN)

        except Exception as e:
            print("=== ERREUR VALIDATION BACKEND ===")
            traceback.print_exc()
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=['post', 'patch', 'put'])
    def refuser(self, request, pk=None):
        try:
            demande = self.get_object()
            user = request.user
            commentaire = str(request.data.get('commentaire') or request.data.get('motif') or '').strip()
            role = str(getattr(user, 'role', '')).upper().strip()
            code_service = str(getattr(getattr(user, 'service', None), 'code', '') or '').upper()

            est_chef = role in ['CHEF_SERVICE', 'CHEF'] and demande.statut == 'EN_ATTENTE_CHEF'
            est_chef_rh = (
                getattr(user, 'est_rh_general', False)
                or user.is_superuser
                or role in ['ADMIN', 'SUPERADMIN']
                or (role in ['CHEF_SERVICE', 'CHEF'] and 'RH' in code_service)
            ) and demande.statut in ['EN_ATTENTE_RH', 'EN_ATTENTE_SANTE']

            if not est_chef and not est_chef_rh:
                return Response({'error': 'Non autorisé à refuser cette demande.'}, status=status.HTTP_403_FORBIDDEN)

            # RG7 : le motif est obligatoire, y compris si l'interface est contournée.
            if not commentaire:
                return Response({'error': 'Le motif du refus est obligatoire.'}, status=status.HTTP_400_BAD_REQUEST)

            demande.statut = 'REFUSEE_RH' if est_chef_rh else 'REFUSEE_CHEF'
            demande.save()

            EtapeValidation.objects.create(
                demande=demande,
                validateur=user,
                role_validateur='RH_GENERAL' if est_chef_rh else 'CHEF_SERVICE',
                decision='REFUSE',
                commentaire=commentaire
            )

            return Response({'status': 'Demande refusée'}, status=status.HTTP_200_OK)

        except Exception as e:
            print("=== ERREUR REFUS BACKEND ===")
            traceback.print_exc()
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @action(detail=True, methods=['post', 'patch', 'put'])
    def annuler(self, request, pk=None):
        try:
            demande = self.get_object()
            user = request.user
            role = str(getattr(user, 'role', '')).upper().strip()
            code_service = str(getattr(getattr(user, 'service', None), 'code', '') or '').upper()

            est_proprietaire = (demande.utilisateur_id == user.id)

            service_user_id = getattr(user, 'service_id', None) or getattr(getattr(user, 'service', None), 'id', None)
            service_demandeur_id = getattr(demande.utilisateur, 'service_id', None) or getattr(getattr(demande.utilisateur, 'service', None), 'id', None)

            meme_service = (service_user_id is not None and service_user_id == service_demandeur_id)

            est_chef_du_demandeur = (role in ['CHEF_SERVICE', 'CHEF'] and meme_service)
            
            est_chef_rh = (
                getattr(user, 'est_rh_general', False)
                or user.is_superuser
                or role in ['ADMIN', 'SUPERADMIN']
                or (role in ['CHEF_SERVICE', 'CHEF'] and 'RH' in code_service)
            )

            chef_autorise = est_chef_du_demandeur and demande.statut in ['EN_ATTENTE_CHEF', 'EN_ATTENTE_RH', 'VALIDEE', 'VALIDE']

            if not est_proprietaire and not chef_autorise and not est_chef_rh:
                return Response({'error': 'Action non autorisée sur cette demande.'}, status=status.HTTP_403_FORBIDDEN)

            statuts_en_cours = ['EN_ATTENTE_CHEF', 'EN_ATTENTE_SANTE', 'EN_ATTENTE_RH']
            statut_valide = demande.statut in ['VALIDEE', 'VALIDE']

            if demande.statut not in statuts_en_cours and not statut_valide:
                return Response({'error': 'Cette demande ne peut plus être annulée.'}, status=status.HTTP_400_BAD_REQUEST)

            if est_proprietaire and not est_chef_du_demandeur and not est_chef_rh and statut_valide and demande.date_debut <= date.today():
                return Response({'error': 'Impossible d\'annuler un congé déjà commencé ou passé.'}, status=status.HTTP_400_BAD_REQUEST)

            libelle_clean = nettoyer_chaine(getattr(demande.type_conge, 'libelle', ''))
            type_id = getattr(demande.type_conge, 'id', None)

            if statut_valide and (type_id == 1 or 'annuel' in libelle_clean or 'administratif' in libelle_clean):
                annee_actuelle = demande.date_debut.year
                solde = SoldeConge.objects.filter(utilisateur=demande.utilisateur, annee=annee_actuelle).first()
                if solde:
                    solde.jours_consommes = max(0.0, float(solde.jours_consommes) - float(demande.nombre_jours))
                    solde.save()

            if statut_valide and (type_id == 2 or 'pelerinage' in libelle_clean or 'hajj' in libelle_clean):
                agent = demande.utilisateur
                if hasattr(agent, 'pelerinage_utilise'):
                    agent.pelerinage_utilise = False
                    agent.save()

            demande.statut = 'ANNULEE'
            demande.save()

            role_actuel = 'CHEF' if (est_chef_du_demandeur and not est_proprietaire) else ('RH' if est_chef_rh and not est_proprietaire else 'EMPLOYE')
            
            commentaire_motif = request.data.get('commentaire', f"Demande annulée par {user.get_full_name() or user.username}.")
            
            EtapeValidation.objects.create(
                demande=demande,
                validateur=user,
                role_validateur=role_actuel,
                decision='ANNULEE',
                commentaire=commentaire_motif
            )

            return Response({'status': 'Demande annulée avec succès.'}, status=status.HTTP_200_OK)

        except Exception as e:
            print("=== ERREUR ANNULATION BACKEND ===")
            traceback.print_exc()
            return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# 🏢 CORRECTION DE SOLDE
class CorrectionSoldeViewSet(viewsets.ModelViewSet):
    serializer_class = CorrectionSoldeSerializer
    authentication_classes = [JWTAuthentication]
    permission_classes = [permissions.IsAuthenticated]
    # Une correction est une trace : elle ne se modifie pas et ne s'efface pas.
    http_method_names = ['get', 'post', 'head', 'options']

    def get_queryset(self):
        user = self.request.user
        corrections = CorrectionSolde.objects.order_by('-created_at')
        if a_droits_rh(user):
            return corrections
        if user.role == 'CHEF_SERVICE' and user.service_id:
            return corrections.filter(utilisateur__service_id=user.service_id)
        return corrections.filter(utilisateur=user)

    def perform_create(self, serializer):
        user = self.request.user
        agent = serializer.validated_data['utilisateur']
        solde = serializer.validated_data.get('solde_conge')
        nouveau_solde = serializer.validated_data['nouveau_solde']

        # Un chef corrige les soldes de son service, mais jamais le sien.
        chef_autorise = (
            user.role == 'CHEF_SERVICE'
            and user.service_id is not None
            and user.service_id == agent.service_id
            and user.id != agent.id
        )
        if not a_droits_rh(user) and not chef_autorise:
            raise PermissionDenied("Vous ne pouvez pas corriger le solde de cet agent.")
        if solde and solde.utilisateur_id != agent.id:
            raise ValidationError({'solde_conge': "Ce solde n'appartient pas à l'agent indiqué."})
        if nouveau_solde < 0:
            raise ValidationError({'nouveau_solde': "Le nouveau solde doit être positif ou nul."})

        with transaction.atomic():
            serializer.save(cree_par=user)
            if solde:
                solde.droits_acquis = nouveau_solde + solde.jours_consommes - solde.jours_reportes
                solde.save()


# 🏢 HISTORIQUE DES ÉTAPES DE VALIDATION (lecture seule : créées par valider, refuser et annuler)
class EtapeValidationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = EtapeValidationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        # Mêmes règles de visibilité que les demandes.
        demandes = DemandeCongeViewSet(request=self.request).get_queryset()
        return EtapeValidation.objects.filter(demande__in=demandes.order_by()).order_by('date_decision')
