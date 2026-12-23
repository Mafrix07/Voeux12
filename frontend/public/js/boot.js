// Avant le premier affichage : ne pas montrer l’accueil à qui arrive par une invitation.
if (/[?&]c=/.test(location.search) || ["#creer", "#offrir"].includes(location.hash)) {
  document.documentElement.classList.add("in-app");
}
