LANGUAGES = {'en': 'English', 'ta': 'தமிழ்', 'hi': 'हिन्दी', 'ml': 'മലയാളം'}

TEXT = {
    'ta': {
        'Welcome! How would you like to continue?': 'வரவேற்கிறோம்! எப்படி தொடர விரும்புகிறீர்கள்?',
        'Choose your portal to get started.': 'தொடங்க உங்கள் கணக்கு வகையைத் தேர்ந்தெடுக்கவும்.',
        'Customer Login': 'வாடிக்கையாளர் உள்நுழைவு', 'Worker Login': 'பணியாளர் உள்நுழைவு',
        'Find and book trusted services.': 'நம்பகமான சேவைகளைக் கண்டறிந்து முன்பதிவு செய்யுங்கள்.',
        'Manage your work and service requests.': 'உங்கள் பணிகளையும் சேவை கோரிக்கைகளையும் நிர்வகிக்கவும்.',
        'Explore services': 'சேவைகளை ஆராயுங்கள்', 'Explore': 'ஆராயுங்கள்', 'Customer login': 'வாடிக்கையாளர் உள்நுழைவு',
        'Worker login': 'பணியாளர் உள்நுழைவு', 'Get started': 'தொடங்குங்கள்', 'My dashboard': 'எனது பலகை',
        'Log out': 'வெளியேறு', 'Language': 'மொழி', 'Welcome!': 'வரவேற்கிறோம்!',
        'What can we help with?': 'என்ன உதவி தேவை?', 'All services': 'அனைத்து சேவைகள்',
        'Your neighborhood': 'உங்கள் பகுதி', 'Meet your neighbors.': 'உள்ளூர் பணியாளர்கள்',
    },
    'hi': {
        'Welcome! How would you like to continue?': 'स्वागत है! आप कैसे आगे बढ़ना चाहेंगे?',
        'Choose your portal to get started.': 'शुरू करने के लिए अपना पोर्टल चुनें।',
        'Customer Login': 'ग्राहक लॉगिन', 'Worker Login': 'कर्मचारी लॉगिन',
        'Find and book trusted services.': 'भरोसेमंद सेवाएँ खोजें और बुक करें।',
        'Manage your work and service requests.': 'अपने काम और सेवा अनुरोधों को प्रबंधित करें।',
        'Explore services': 'सेवाएँ देखें', 'Explore': 'देखें', 'Customer login': 'ग्राहक लॉगिन',
        'Worker login': 'कर्मचारी लॉगिन', 'Get started': 'शुरू करें', 'My dashboard': 'मेरा डैशबोर्ड',
        'Log out': 'लॉग आउट', 'Language': 'भाषा', 'Welcome!': 'स्वागत है!',
        'What can we help with?': 'आपको किस मदद की ज़रूरत है?', 'All services': 'सभी सेवाएँ',
        'Your neighborhood': 'आपका क्षेत्र', 'Meet your neighbors.': 'स्थानीय कर्मचारी',
    },
    'ml': {
        'Welcome! How would you like to continue?': 'സ്വാഗതം! എങ്ങനെ തുടരാൻ ആഗ്രഹിക്കുന്നു?',
        'Choose your portal to get started.': 'തുടങ്ങാൻ നിങ്ങളുടെ പോർട്ടൽ തിരഞ്ഞെടുക്കുക.',
        'Customer Login': 'ഉപഭോക്തൃ ലോഗിൻ', 'Worker Login': 'തൊഴിലാളി ലോഗിൻ',
        'Find and book trusted services.': 'വിശ്വസനീയമായ സേവനങ്ങൾ കണ്ടെത്തി ബുക്ക് ചെയ്യുക.',
        'Manage your work and service requests.': 'നിങ്ങളുടെ ജോലിയും സേവന അഭ്യർത്ഥനകളും നിയന്ത്രിക്കുക.',
        'Explore services': 'സേവനങ്ങൾ കാണുക', 'Explore': 'കാണുക', 'Customer login': 'ഉപഭോക്തൃ ലോഗിൻ',
        'Worker login': 'തൊഴിലാളി ലോഗിൻ', 'Get started': 'തുടങ്ങുക', 'My dashboard': 'എന്റെ ഡാഷ്ബോർഡ്',
        'Log out': 'ലോഗ് ഔട്ട്', 'Language': 'ഭാഷ', 'Welcome!': 'സ്വാഗതം!',
        'What can we help with?': 'എന്താണ് സഹായം വേണ്ടത്?', 'All services': 'എല്ലാ സേവനങ്ങളും',
        'Your neighborhood': 'നിങ്ങളുടെ പ്രദേശം', 'Meet your neighbors.': 'പ്രാദേശിക തൊഴിലാളികൾ',
    },
}

def translate(text, language):
    return TEXT.get(language, {}).get(text, text)
