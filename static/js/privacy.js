// The privacy page: only its words, from config/language.yaml.
document.addEventListener( "DOMContentLoaded" , async () => {
  await I18n.load();
  I18n.apply( document );
} );
