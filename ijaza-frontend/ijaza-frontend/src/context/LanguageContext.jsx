import React, { createContext, useContext, useState, useEffect } from "react";

const translations = {
  fr: {
    // Roles
    role_EMPLOYE: "Espace employé",
    role_CHEF_SERVICE: "Chef de service",
    role_RH: "Ressources humaines",
    role_ADMIN: "Administration",

    // Section Titres
    myLeaves: "Mes congés",
    myService: "Mon service",
    hrSpace: "Espace RH",
    overview: "Vue d'ensemble",
    systemMgmt: "Gestion Système",
    preferences: "Préférences",

    // Navigation Labels
    dashboard: "Tableau de bord",
    dashboardRh: "Tableau de bord RH",
    dashboardAdmin: "Tableau de bord Admin",
    newRequest: "Nouvelle demande",
    history: "Mes demandes de congé",
    globalHistory: "Historique Global",
    requestsToValidate: "Demandes à valider",
    validationRequests: "Validation des demandes",
    teamPlanning: "Planning équipe",
    globalPlanning: "Planning global",
    agentHistory: "Historique des employés", // 👈 Modifié ici (ex: Historique des agents)
    balanceCorrection: "Régularisation solde",
    globalBalances: "Vue globale des soldes",
    reports: "Rapports statistiques",
    employees: "Gestion des Employés",
    structure: "Structure Organisationnelle",
    holidays: "Jours Fériés",
    leaveTypes: "Types de Congés",
    profile: "Mon Profil",
    settings: "Paramètres (Langue / Mode)",
    logout: "Déconnexion",
    support: "Support technique",

    // Assistant IA
    assistant: "Assistant congés",
    assistantIntro: "Posez une question sur les règles de congé de l'application Ijaza.",
    assistantDisclaimer: "Réponses indicatives, à confirmer auprès du service RH",
    assistantQuestion: "Votre question",
    assistantPlaceholder: "Ex. : Combien de jours dure le congé de paternité ?",
    assistantPrivacy: "N'indiquez aucune information personnelle.",
    assistantSend: "Envoyer",
    assistantLoading: "Recherche en cours...",
    assistantSources: "Sources",
    assistantPage: "page",
    assistantErr_index_vide: "L'assistant n'est pas prêt : aucun document n'est indexé. Contactez l'administrateur.",
    assistantErr_cle_absente: "L'assistant n'est pas configuré. Contactez l'administrateur.",
    assistantErr_limite_atteinte: "Trop de questions en peu de temps. Réessayez dans une minute.",
    assistantErr_llm_indisponible: "Le service de réponse est indisponible. Réessayez plus tard.",
    assistantErr_reseau: "Une erreur est survenue. Vérifiez votre connexion et réessayez.",
  },
  ar: {
    // Roles
    role_EMPLOYE: "فضاء الموظف",
    role_CHEF_SERVICE: "رئيس المصلحة",
    role_RH: "الموارد البشرية",
    role_ADMIN: "الإدارة",

    // Section Titres
    myLeaves: "إجازاتي",
    myService: "مصلحتي",
    hrSpace: "فضاء الموارد البشرية",
    overview: "نظرة عامة",
    systemMgmt: "إدارة النظام",
    preferences: "التفضيلات",

    // Navigation Labels
    dashboard: "لوحة التحكم",
    dashboardRh: "لوحة تحكم الموارد البشرية",
    dashboardAdmin: "لوحة تحكم الإدارة",
    newRequest: "طلب جديد",
    history: "طلبات الإجازة الخاصة بي",
    globalHistory: "السجل العام",
    requestsToValidate: "طلبات للتحقق",
    validationRequests: "التحقق من الطلبات",
    teamPlanning: "جدول الفريق",
    globalPlanning: "الجدول العام",
    agentHistory: "سجل الموظفين",
    balanceCorrection: "تسوية الرصيد",
    globalBalances: "عرض شامل للأرصدة",
    reports: "التقارير الإحصائية",
    employees: "إدارة الموظفين",
    structure: "الهيكل التنظيمي",
    holidays: "العطل الرسمية",
    leaveTypes: "أنواع الإجازات",
    profile: "الملف الشخصي",
    settings: "الإعدادات (اللغة / الوضع)",
    logout: "تسجيل الخروج",
    support: "الدعم الفني",

    // Assistant IA
    assistant: "مساعد الإجازات",
    assistantIntro: "اطرح سؤالاً حول قواعد الإجازات في تطبيق إجازة. يُرجى الكتابة بالفرنسية: الوثائق والإجابات بالفرنسية.",
    assistantDisclaimer: "إجابات استرشادية، يُرجى تأكيدها لدى مصلحة الموارد البشرية",
    assistantQuestion: "سؤالك",
    assistantPlaceholder: "Ex. : Combien de jours dure le congé de paternité ?",
    assistantPrivacy: "لا تُدخل أي معلومات شخصية.",
    assistantSend: "إرسال",
    assistantLoading: "جارٍ البحث...",
    assistantSources: "المصادر",
    assistantPage: "الصفحة",
    assistantErr_index_vide: "المساعد غير جاهز: لا توجد وثائق مفهرسة. اتصل بالمسؤول.",
    assistantErr_cle_absente: "لم يتم إعداد المساعد. اتصل بالمسؤول.",
    assistantErr_limite_atteinte: "أسئلة كثيرة في وقت قصير. أعد المحاولة بعد دقيقة.",
    assistantErr_llm_indisponible: "خدمة الإجابة غير متاحة. أعد المحاولة لاحقاً.",
    assistantErr_reseau: "حدث خطأ. تحقق من اتصالك وأعد المحاولة.",
  },
  en: {
    // Roles
    role_EMPLOYE: "Employee Space",
    role_CHEF_SERVICE: "Head of Department",
    role_RH: "Human Resources",
    role_ADMIN: "Administration",

    // Section Titres
    myLeaves: "My Leaves",
    myService: "My Department",
    hrSpace: "HR Space",
    overview: "Overview",
    systemMgmt: "System Management",
    preferences: "Preferences",

    // Navigation Labels
    dashboard: "Dashboard",
    dashboardRh: "HR Dashboard",
    dashboardAdmin: "Admin Dashboard",
    newRequest: "New Request",
    history: "My Leave Requests",
    globalHistory: "Global History",
    requestsToValidate: "Requests to Validate",
    validationRequests: "Request Validation",
    teamPlanning: "Team Schedule",
    globalPlanning: "Global Schedule",
    agentHistory: "Employee History", // 👈 Modifié ici
    balanceCorrection: "Balance Regularization",
    globalBalances: "Global Balances View",
    reports: "Statistical Reports",
    employees: "Employee Management",
    structure: "Organizational Structure",
    holidays: "Public Holidays",
    leaveTypes: "Leave Types",
    profile: "My Profile",
    settings: "Settings (Language / Mode)",
    logout: "Log out",
    support: "Technical Support",

    // Assistant IA
    assistant: "Leave Assistant",
    assistantIntro: "Ask a question about the leave rules of the Ijaza application. Please write in French: the documents and answers are in French.",
    assistantDisclaimer: "Answers are indicative only, please confirm with the HR department",
    assistantQuestion: "Your question",
    assistantPlaceholder: "Ex. : Combien de jours dure le congé de paternité ?",
    assistantPrivacy: "Do not enter any personal information.",
    assistantSend: "Send",
    assistantLoading: "Searching...",
    assistantSources: "Sources",
    assistantPage: "page",
    assistantErr_index_vide: "The assistant is not ready: no document is indexed. Contact the administrator.",
    assistantErr_cle_absente: "The assistant is not configured. Contact the administrator.",
    assistantErr_limite_atteinte: "Too many questions in a short time. Try again in a minute.",
    assistantErr_llm_indisponible: "The answering service is unavailable. Try again later.",
    assistantErr_reseau: "Something went wrong. Check your connection and try again.",
  },
};

const LanguageContext = createContext();

export function LanguageProvider({ children }) {
  const [langue, setLangue] = useState(
    () => localStorage.getItem("app_langue") || "fr"
  );

  useEffect(() => {
    localStorage.setItem("app_langue", langue);
    if (langue === "ar") {
      document.documentElement.dir = "rtl";
      document.documentElement.lang = "ar";
    } else {
      document.documentElement.dir = "ltr";
      document.documentElement.lang = langue;
    }
  }, [langue]);

  const t = (key) => translations[langue]?.[key] || translations["fr"][key] || key;

  return (
    <LanguageContext.Provider value={{ langue, setLangue, t }}>
      {children}
    </LanguageContext.Provider>
  );
}

export const useLanguage = () => useContext(LanguageContext);