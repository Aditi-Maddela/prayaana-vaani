"""
data.py - everything the app KNOWS about places and words (no logic here).

  1. STOPS          every stop/stage, with English / Telugu / Hindi names + nicknames
  2. ROUTES         real TGSRTC corridors: stop order + distance (km) from origin
  3. TICKET_TYPES   Mahalakshmi, Senior pass, Student pass, Full ticket
  4. WORD LISTS     numbers, ticket words, command words in 3 languages/scripts

Fares live in fares.py.  Distances are APPROXIMATE road distances (public maps),
because TGSRTC does not publish stage-wise distance tables.
"""

# ---------------------------------------------------------------------------
# 1. STOPS   id -> (English, Telugu, Hindi, [other spellings / nicknames])
# The 3 names are aliases automatically. nlu.py also transliterates Telugu and
# Hindi speech into Latin letters, so "కోఠి" and "Koti" meet in the middle even
# without a hand-written alias.
# ---------------------------------------------------------------------------
STOPS = {
    # --- Hyderabad: CBIT college corridor (R39) -----------------------------
    "ashtalakshmi": ("Ashtalakshmi Temple", "అష్టలక్ష్మి ఆలయం", "अष्टलक्ष्मी मंदिर",
                     ["ashtalakshmi", "ashta lakshmi temple", "అష్టలక్ష్మి గుడి"]),
    "kothapet": ("Kothapet", "కొత్తపేట", "कोठापेट", ["kotha pet", "kottapet"]),
    "chaitanyapuri": ("Chaitanyapuri", "చైతన్యపురి", "चैतन्यपुरी", ["chaitanya puri"]),
    "dilsukhnagar": ("Dilsukhnagar", "దిల్‌సుఖ్‌నగర్", "दिलसुखनगर",
                     ["dilsukh nagar", "dsnr", "dilshuknagar"]),
    "moosarambagh": ("Moosarambagh", "మూసారాంబాగ్", "मूसारामबाग", ["musarambagh"]),
    "malakpet": ("Malakpet", "మలక్‌పేట", "मलकपेट", ["malakpeta"]),
    "nalgonda_x": ("Nalgonda X Road", "నల్గొండ క్రాస్ రోడ్", "नलगोंडा क्रॉस रोड",
                   ["nalgonda x roads", "nalgonda cross road", "nalgonda chowrasta",
                    "నల్గొండ చౌరస్తా"]),
    "koti": ("Koti", "కోఠి", "कोठी", ["kothi", "కోటి", "कोटी", "koti women's college"]),
    "abids": ("Abids", "ఆబిడ్స్", "आबिड्स", ["abid", "abids circle", "అబిడ్స్"]),
    "lakdikapul": ("Lakdikapul", "లక్డీకాపూల్", "लकड़ी का पुल",
                   ["lakdi ka pul", "lakadikapul", "lakdikapool", "లక్డికాపుల్"]),
    "mehdipatnam": ("Mehdipatnam", "మెహదీపట్నం", "मेहदीपटनम",
                    ["mehedipatnam", "mehdipatanam", "మెహిదీపట్నం"]),
    "langar_houz": ("Langar Houz", "లంగర్ హౌస్", "लंगर हौज़",
                    ["langar house", "langar hauz", "langer house", "लंगर हाउस"]),
    "sun_city": ("Sun City", "సన్ సిటీ", "सन सिटी", ["suncity"]),
    "bandlaguda": ("Bandlaguda", "బండ్లగూడ", "बंडलागुडा", ["bandla guda", "bandlaguda jagir"]),
    "kali_mandir": ("Kali Mandir", "కాళీ మందిర్", "काली मंदिर", ["kali temple", "కాళీ గుడి"]),
    "appa_junction": ("Appa Junction", "అప్పా జంక్షన్", "अप्पा जंक्शन",
                      ["appa", "appa jn", "అప్ప జంక్షన్"]),
    # CBIT's 2025-26 route sheet: buses at Appa Junction head "toward Narsingi" to CBIT.
    "narsingi": ("Narsingi", "నార్సింగి", "नारसिंगी", ["narsingi x road", "narsingi circle"]),
    "cbit": ("CBIT", "సీబీఐటీ", "सीबीआईटी",
             ["c b i t", "see bit", "sea bit", "c bit", "cbit college",
              "chaitanya bharathi", "chaitanya bharati",
              # Gandipet is the locality CBIT is in, not a separate stop on R39.
              "gandipet", "గండిపేట", "गंडीपेट",
              "సిబిఐటి", "సీబీఐటి", "చైతన్య భారతి", "सी बी आई टी", "चैतन्य भारती"]),

    # --- Hyderabad: Koti -> Patancheru (NH-65 city corridor) ----------------
    "nampally": ("Nampally", "నాంపల్లి", "नामपल्ली", ["nampalli", "nampally station"]),
    "khairatabad": ("Khairatabad", "ఖైరతాబాద్", "खैरताबाद", ["khairtabad"]),
    "punjagutta": ("Punjagutta", "పంజాగుట్ట", "पंजागुट्टा", ["panjagutta"]),
    "ameerpet": ("Ameerpet", "అమీర్‌పేట", "अमीरपेट", ["ameer pet", "amirpet"]),
    "sr_nagar": ("SR Nagar", "ఎస్ఆర్ నగర్", "एसआर नगर", ["s r nagar", "sanjeeva reddy nagar"]),
    "erragadda": ("Erragadda", "ఎర్రగడ్డ", "एर्रागड्डा", ["erragada", "yerragadda"]),
    "bharat_nagar": ("Bharat Nagar", "భరత్ నగర్", "भरत नगर", ["bharath nagar"]),
    "moosapet": ("Moosapet", "మూసాపేట", "मूसापेट", ["musapet"]),
    "kukatpally": ("Kukatpally", "కూకట్‌పల్లి", "कूकटपल्ली", ["kukatpalli", "kukatpally y junction"]),
    "kphb": ("KPHB Colony", "కేపీహెచ్‌బీ కాలనీ", "केपीएचबी कॉलोनी",
             ["kphb", "k p h b", "kukatpally housing board"]),
    "jntu": ("JNTU", "జేఎన్‌టీయూ", "जेएनटीयू", ["j n t u", "jntu college"]),
    "miyapur": ("Miyapur", "మియాపూర్", "मियापुर", ["miyapoor", "miyapur x road"]),
    "chandanagar": ("Chandanagar", "చందానగర్", "चंदानगर", ["chanda nagar"]),
    "bhel": ("BHEL", "బీహెచ్ఈఎల్", "भेल", ["b h e l", "bhel township", "bhel x road"]),
    "patancheru": ("Patancheru", "పటాన్‌చెరు", "पटानचेरु", ["patancheruvu", "patancheru bus station"]),

    # --- Hyderabad: Secunderabad -> Uppal (city) ----------------------------
    "secunderabad": ("Secunderabad", "సికింద్రాబాద్", "सिकंदराबाद",
                     ["secbad", "sec bad", "secunderabad station", "sikindrabad",
                      "secundrabad", "సికిందరాబాద్"]),
    "alugaddabavi": ("Alugaddabavi", "ఆలుగడ్డబావి", "आलुगड्डाबावी", ["alugadda bavi"]),
    "mettuguda": ("Mettuguda", "మెట్టుగూడ", "मेट्टूगुडा", ["mettu guda"]),
    "tarnaka": ("Tarnaka", "తార్నాక", "तरनाका", ["tar naka"]),
    "habsiguda": ("Habsiguda", "హబ్సిగూడ", "हब्सीगुडा", ["habsi guda"]),
    "ngri": ("NGRI", "ఎన్జీఆర్ఐ", "एनजीआरआई", ["n g r i"]),
    "survey_of_india": ("Survey of India", "సర్వే ఆఫ్ ఇండియా", "सर्वे ऑफ इंडिया", ["survey"]),
    # "uppal" alone is a deliberate alias of both Uppal stops -> "Which one?"
    "uppal_x_road": ("Uppal X Road", "ఉప్పల్ క్రాస్ రోడ్", "उप्पल क्रॉस रोड",
                     ["uppal", "uppal x roads", "uppal cross road", "uppal ring road"]),
    "uppal_depot": ("Uppal Depot", "ఉప్పల్ డిపో", "उप्पल डिपो", ["uppal", "uppal bus depot"]),

    # --- District: MGBS -> Warangal (NH-163) --------------------------------
    "mgbs": ("MGBS", "ఎంజీబీఎస్", "एमजीबीएस",
             ["m g b s", "mahatma gandhi bus station", "imlibun", "imliban",
              "hyderabad bus stand", "ఇమ్లీబన్"]),
    "amberpet": ("Amberpet", "అంబర్‌పేట", "अंबरपेट", ["amberpeta"]),
    "ghatkesar": ("Ghatkesar", "ఘట్‌కేసర్", "घटकेसर", ["ghatkesar x road"]),
    "bibinagar": ("Bibinagar", "బీబీనగర్", "बीबीनगर", ["bibi nagar"]),
    "bhongir": ("Bhongir", "భువనగిరి", "भोंगीर", ["bhuvanagiri", "bhongiri", "भुवनगिरी"]),
    "aler": ("Aler", "ఆలేరు", "आलेर", ["aleru"]),
    "jangaon": ("Jangaon", "జనగామ", "जनगांव", ["janagama", "jangoan"]),
    "raghunathpally": ("Raghunathpally", "రఘునాథపల్లి", "रघुनाथपल्ली", ["raghunathapalli"]),
    "station_ghanpur": ("Station Ghanpur", "స్టేషన్ ఘన్‌పూర్", "स्टेशन घनपुर",
                        ["station ghanpur", "ghanpur station", "ghanpur"]),
    "kazipet": ("Kazipet", "కాజీపేట", "काजीपेट", ["kazipet junction", "khazipet"]),
    "hanamkonda": ("Hanamkonda", "హనుమకొండ", "हनमकोंडा", ["hanumakonda", "hanmakonda"]),
    "warangal": ("Warangal", "వరంగల్", "वरंगल", ["warangal bus station", "orugallu"]),

    # --- District: JBS -> Karimnagar (Rajiv Rahadari) -----------------------
    "jbs": ("JBS", "జేబీఎస్", "जेबीएस",
            ["j b s", "jubilee bus station", "jubilee bus stand", "జూబ్లీ బస్ స్టేషన్"]),
    "alwal": ("Alwal", "అల్వాల్", "अलवाल", []),
    "thumkunta": ("Thumkunta", "తూంకుంట", "तूमकुंटा", ["tumkunta"]),
    "shamirpet": ("Shamirpet", "శామీర్‌పేట", "शमीरपेट", ["shameerpet"]),
    "gajwel": ("Gajwel", "గజ్వేల్", "गजवेल", []),
    "pragnapur": ("Pragnapur", "ప్రజ్ఞాపూర్", "प्रज्ञापुर", ["pragnapur x road", "prajnapur"]),
    "kukunoorpally": ("Kukunoorpally", "కుకునూర్‌పల్లి", "कुकुनूरपल्ली", ["kukunur palli"]),
    "siddipet": ("Siddipet", "సిద్దిపేట", "सिद्दिपेट", ["siddipeta"]),
    "bejjanki": ("Bejjanki", "బెజ్జంకి", "बेज्जंकी", []),
    "thimmapur": ("Thimmapur", "తిమ్మాపూర్", "तिम्मापुर", ["lmd colony", "timmapur"]),
    "alugunoor": ("Alugunoor", "అల్గునూర్", "अलगुनूर", ["algunoor", "alugunur"]),
    "karimnagar": ("Karimnagar", "కరీంనగర్", "करीमनगर", ["karimnagar bus station", "karimnagar bus stand"]),

    # --- District: MGBS -> Nalgonda ------------------------------------------
    "lb_nagar": ("LB Nagar", "ఎల్బీ నగర్", "एलबी नगर", ["l b nagar", "lal bahadur nagar"]),
    "hayathnagar": ("Hayathnagar", "హయత్‌నగర్", "हयातनगर", ["hayat nagar"]),
    "abdullapurmet": ("Abdullapurmet", "అబ్దుల్లాపూర్‌మెట్", "अब्दुल्लापुरमेट", ["abdullapur met"]),
    "choutuppal": ("Choutuppal", "చౌటుప్పల్", "चौटुप्पल", ["chautuppal"]),
    "chityal": ("Chityal", "చిట్యాల", "चिट्याल", ["chityala"]),
    "narketpally": ("Narketpally", "నార్కట్‌పల్లి", "नार्कटपल्ली", ["narketpalli", "narkatpally"]),
    "nalgonda": ("Nalgonda", "నల్గొండ", "नलगोंडा", ["nalgonda bus station", "nalagonda"]),

    # --- City route 219: Secunderabad -> Patancheru ---------------------------
    "paradise": ("Paradise", "ప్యారడైజ్", "पैराडाइज", ["paradise circle", "paradise x road"]),
    "balanagar_hyd": ("Balanagar", "బాలానగర్", "बालानगर", ["balanagar x road", "balanagar hyderabad"]),
    "lingampally": ("Lingampally", "లింగంపల్లి", "लिंगमपल्ली", ["lingampalli", "lingampally station"]),

    # --- City route 10H: Secunderabad -> Kondapur (Nov 2026 KBR-park diversion)
    "maitrivanam": ("Maitrivanam", "మైత్రివనం", "मैत्रीवनम", ["maitri vanam", "ameerpet maitrivanam"]),
    "yousufguda": ("Yousufguda X Roads", "యూసుఫ్‌గూడ", "यूसुफगुडा",
                   ["yousufguda", "yusufguda", "yousufguda x road", "yusufguda x roads"]),
    "venkatagiri": ("Venkatagiri", "వెంకటగిరి", "वेंकटगिरी", ["vengal rao nagar", "venkatagiri colony"]),
    "peddamma_temple": ("Peddamma Temple", "పెద్దమ్మ గుడి", "पेद्दम्मा मंदिर",
                        ["peddamma gudi", "peddamma", "jubilee hills peddamma temple"]),
    "madhapur_ps": ("Madhapur Police Station", "మాదాపూర్", "माधापुर",
                    ["madhapur", "madhapur ps", "madhapur police station"]),
    "kondapur": ("Kondapur", "కొండాపూర్", "कोंडापुर", ["kondapur x road", "kondapur depot"]),

    # --- Pushpak west: Miyapur X Road -> RGIA (zone fares by boarding point)
    "allwyn_x_road": ("Allwyn X Road", "ఆల్విన్ క్రాస్ రోడ్", "ऑलविन क्रॉस रोड",
                      ["allwyn x roads", "allwyn cross road", "allwyn colony"]),
    "kothaguda": ("Kothaguda", "కొత్తగూడ", "कोत्तागुडा", ["kothaguda x road", "kotha guda"]),
    "shilparamam": ("Shilparamam", "శిల్పారామం", "शिल्परामम", ["shilparamam hitec city", "silparamam"]),

    # --- Interstate: MGBS -> Vijayawada (NH-65) -----------------------------
    "kodad": ("Kodad", "కోదాడ", "कोदाड", ["kodada"]),

    # --- Airport (Pushpak AC): JBS -> RGIA ----------------------------------
    "paryatak_bhavan": ("Paryatak Bhavan", "పర్యాటక భవన్", "पर्यटक भवन",
                        ["paryatak bhavan begumpet", "begumpet paryatak bhavan"]),
    "nmdc": ("NMDC", "ఎన్ఎండీసీ", "एनएमडीसी", ["n m d c", "nmdc masab tank", "masab tank"]),
    "rgia": ("RGIA Airport", "శంషాబాద్ ఎయిర్‌పోర్ట్", "हवाई अड्डा",
             ["airport", "rgia", "r g i a", "hyderabad airport", "shamshabad airport",
              "ఎయిర్‌పోర్ట్", "ఎయిర్ పోర్ట్", "విమానాశ్రయం", "एयरपोर्ट"]),

    # --- District: Nalgonda -> Miryalaguda (Narketpally-Addanki highway) -----
    "madugulapally": ("Madugulapally", "మాడుగులపల్లి", "माडुगुलापल्ली",
                      ["madgulapally", "madgulapalli", "madugulapalli", "madugulapalle",
                       "madugulapally toll plaza"]),
    "vemulapally": ("Vemulapally", "వేములపల్లి", "वेमुलापल्ली", ["vemulapalli", "vemulapalle"]),
    "miryalaguda": ("Miryalaguda", "మిర్యాలగూడ", "मिर्यालगुडा",
                    ["miryalguda", "miryalagudem", "miryalaguda bus station", "mlg"]),

    # --- District: MGBS -> Mahbubnagar (NH-44 south) ------------------------
    "aramghar": ("Aramghar", "ఆరాంఘర్", "आरामघर", ["aramghar x road"]),
    "shamshabad": ("Shamshabad", "శంషాబాద్", "शमशाबाद", ["shamshabad x road"]),
    "kothur": ("Kothur", "కొత్తూరు", "कोत्तूर", ["kothuru"]),
    "shadnagar": ("Shadnagar", "షాద్‌నగర్", "शादनगर", ["shad nagar"]),
    "balanagar_mbnr": ("Balanagar", "బాలానగర్", "बालानगर", []),
    "rajapur": ("Rajapur", "రాజాపూర్", "राजापुर", []),
    "jadcherla": ("Jadcherla", "జడ్చర్ల", "जडचर्ला", ["jadcharla"]),
    "mahbubnagar": ("Mahbubnagar", "మహబూబ్‌నగర్", "महबूबनगर",
                    ["mahabubnagar", "palamuru", "mahbubnagar bus station"]),

    # --- District: JBS -> Nizamabad (NH-44 north) ---------------------------
    "bowenpally": ("Bowenpally", "బోయిన్‌పల్లి", "बोवेनपल्ली", ["bowenpalli", "boinpally"]),
    "kompally": ("Kompally", "కొంపల్లి", "कोम्पल्ली", ["kompalli"]),
    "medchal": ("Medchal", "మేడ్చల్", "मेडचल", ["medchal checkpost"]),
    "toopran": ("Toopran", "తూప్రాన్", "तूप्रान", ["tupran"]),
    "ramayampet": ("Ramayampet", "రామాయంపేట", "रामायंपेट", ["ramayampeta"]),
    "bhiknoor": ("Bhiknoor", "భిక్నూర్", "भिकनूर", ["bhikkanur"]),
    "kamareddy": ("Kamareddy", "కామారెడ్డి", "कामारेड्डी", ["kamareddi"]),
    "dichpally": ("Dichpally", "డిచ్‌పల్లి", "डिचपल्ली", ["dichpalli"]),
    "nizamabad": ("Nizamabad", "నిజామాబాద్", "निज़ामाबाद", ["nizamabad bus station", "indur"]),

    # --- District: MGBS -> Bhadrachalam (long distance) ---------------------
    "suryapet": ("Suryapet", "సూర్యాపేట", "सूर्यापेट", ["suryapeta"]),
    "khammam": ("Khammam", "ఖమ్మం", "खम्मम", ["khammam bus station"]),
    "kothagudem": ("Kothagudem", "కొత్తగూడెం", "कोठागुडेम", ["kothagudem bus station"]),
    "palvancha": ("Palvancha", "పాల్వంచ", "पालवंचा", ["paloncha"]),
    "bhadrachalam": ("Bhadrachalam", "భద్రాచలం", "भद्राचलम", ["bhadradri"]),

    # --- Known places on NO route here (so we can say "not on this route")
    "charminar": ("Charminar", "చార్మినార్", "चारमीनार", ["char minar"]),
    "gachibowli": ("Gachibowli", "గచ్చిబౌలి", "गाचीबौली", ["gachi bowli"]),
    "begumpet": ("Begumpet", "బేగంపేట", "बेगमपेट", ["begum pet"]),
    "adilabad": ("Adilabad", "ఆదిలాబాద్", "आदिलाबाद", []),

    # --- Karnataka (KA): BMTC city + KSRTC intercity. Kannada names are aliases.
    "kempegowda_bs": ("Majestic", "మెజెస్టిక్", "मैजेस्टिक",
                      ["kempegowda bus station", "kempegowda", "kbs", "majestic bus stand",
                       "ಮೆಜೆಸ್ಟಿಕ್", "ಕೆಂಪೇಗೌಡ ಬಸ್ ನಿಲ್ದಾಣ"]),
    "town_hall": ("Town Hall", "టౌన్ హాల్", "टाउन हॉल", ["townhall", "ಟೌನ್ ಹಾಲ್"]),
    "lalbagh": ("Lalbagh", "లాల్‌బాగ్", "लालबाग", ["lal bagh", "ಲಾಲ್‌ಬಾಗ್"]),
    "dairy_circle": ("Dairy Circle", "డెయిరీ సర్కిల్", "डेयरी सर्कल", ["dairy", "ಡೈರಿ ಸರ್ಕಲ್"]),
    "madiwala": ("Madiwala", "మడివాళ", "मडिवाला", ["madivala", "ಮಡಿವಾಳ"]),
    "silk_board": ("Silk Board", "సిల్క్ బోర్డ్", "सिल्क बोर्ड", ["silkboard", "ಸಿಲ್ಕ್ ಬೋರ್ಡ್"]),
    "bommanahalli": ("Bommanahalli", "బొమ్మనహళ్లి", "बोम्मनहल्ली", ["bommanahalli", "ಬೊಮ್ಮನಹಳ್ಳಿ"]),
    "hosa_road": ("Hosa Road", "హోసా రోడ్", "होसा रोड", ["hosaroad", "ಹೊಸ ರಸ್ತೆ"]),
    "electronic_city": ("Electronic City", "ఎలక్ట్రానిక్ సిటీ", "इलेक्ट्रॉनिक सिटी",
                        ["e city", "ecity", "electronics city", "ಎಲೆಕ್ಟ್ರಾನಿಕ್ ಸಿಟಿ"]),
    "kengeri": ("Kengeri", "కెంగేరి", "केंगेरी", ["ಕೆಂಗೇರಿ"]),
    "bidadi": ("Bidadi", "బిడది", "बिडदी", ["ಬಿಡದಿ"]),
    "ramanagara": ("Ramanagara", "రామనగర", "रामनगर", ["ramanagaram", "ರಾಮನಗರ"]),
    "channapatna": ("Channapatna", "చన్నపట్న", "चन्नपटना", ["chennapatna", "ಚನ್ನಪಟ್ಟಣ"]),
    "maddur": ("Maddur", "మద్దూర్", "मद्दूर", ["ಮದ್ದೂರು"]),
    "mandya": ("Mandya", "మండ్య", "मंड्या", ["ಮಂಡ್ಯ"]),
    "srirangapatna": ("Srirangapatna", "శ్రీరంగపట్నం", "श्रीरंगपट्टन",
                      ["srirangapattana", "ಶ್ರೀರಂಗಪಟ್ಟಣ"]),
    "mysuru": ("Mysuru", "మైసూరు", "मैसूर", ["mysore", "mysuru bus stand", "ಮೈಸೂರು"]),

    # --- Andhra Pradesh (AP): APSRTC Vijayawada -> Guntur ---------------------
    "vijayawada": ("Vijayawada", "విజయవాడ", "विजयवाड़ा",
                   ["bezawada", "pnbs", "pandit nehru bus station", "బెజవాడ"]),
    "tadepalli": ("Tadepalli", "తాడేపల్లి", "ताडेपल्ली", ["tadepalle"]),
    "mangalagiri": ("Mangalagiri", "మంగళగిరి", "मंगलगिरि", ["mangalgiri"]),
    "kaza": ("Kaza", "కాజ", "काज़ा", ["kaja"]),
    "guntur": ("Guntur", "గుంటూరు", "गुंटूर", ["guntur bus station"]),
}

# ---------------------------------------------------------------------------
# 2. ROUTES   real corridors. Each stop is (stop_id, km from origin).
# "services" = the bus categories that actually ply this corridor.
# "state"    = which entry of states.STATES the route belongs to (default TG).
# Every route also exists in the return direction (id + "-R"), built below.
# ---------------------------------------------------------------------------
CITY = ["city_ordinary", "metro_express", "metro_deluxe", "e_express"]

# "kind" groups the routes on screen: city -> "City Services",
# district -> "District Services", airport -> "Airport (Pushpak)".

BASE_ROUTES = [
    {"id": "R39", "kind": "city", "name": "R39 · Ashtalakshmi Temple → CBIT",
     "note": "CBIT college route (stop order from CBIT's published 2025 routes)",
     "services": CITY, "stops": [
        ("ashtalakshmi", 0), ("kothapet", 1.5), ("chaitanyapuri", 2.5),
        ("dilsukhnagar", 4), ("moosarambagh", 5.5), ("malakpet", 7), ("nalgonda_x", 8),
        ("koti", 10), ("abids", 11.5), ("lakdikapul", 13), ("mehdipatnam", 16.5),
        ("langar_houz", 19), ("sun_city", 22), ("bandlaguda", 24), ("kali_mandir", 26),
        ("appa_junction", 28), ("narsingi", 30), ("cbit", 32)]},
    {"id": "219", "kind": "city", "name": "219 · Secunderabad → Patancheru",
     "note": "Stops from reports on the 219 e-Metro AC launch (Dec 2023); km approximate",
     "services": ["city_ordinary", "metro_express", "metro_deluxe", "e_metro_ac"], "stops": [
        ("secunderabad", 0), ("paradise", 1.5), ("bowenpally", 5), ("balanagar_hyd", 9),
        ("kukatpally", 13), ("miyapur", 19), ("lingampally", 24), ("bhel", 27),
        ("patancheru", 32)]},
    {"id": "10H", "kind": "city", "name": "10H · Secunderabad → Kondapur",
     "note": "Stops per the Nov 2026 KBR-park diversion (Siasat / Telangana Today); km approximate",
     "services": ["city_ordinary", "metro_express", "metro_deluxe", "metro_luxury_ac"], "stops": [
        ("secunderabad", 0), ("begumpet", 5), ("maitrivanam", 8), ("yousufguda", 10),
        ("venkatagiri", 11.5), ("peddamma_temple", 13.5), ("madhapur_ps", 15.5),
        ("kondapur", 19)]},
    {"id": "PUSHPAK-MYP", "kind": "airport", "name": "Pushpak · Miyapur → RGIA Airport",
     "note": "Zone fares by boarding point (airportbus.in, Oct 2026); stop order from public maps, "
             "km approximate",
     "services": ["pushpak_ac"], "stops": [
        ("miyapur", 0), ("allwyn_x_road", 4), ("kothaguda", 8), ("shilparamam", 10.5),
        ("gachibowli", 13), ("rgia", 45)]},
    {"id": "PUSHPAK-AC", "kind": "airport", "name": "Pushpak AC · JBS → RGIA Airport",
     "note": "Pushpak 'AC' route via Paryatak Bhavan, NMDC, Mehdipatnam, Aramghar; km approximate",
     "services": ["pushpak_ac"], "stops": [
        ("jbs", 0), ("secunderabad", 2), ("paryatak_bhavan", 6), ("nmdc", 12),
        ("mehdipatnam", 14), ("aramghar", 24), ("shamshabad", 33), ("rgia", 40)]},
    {"id": "KOTI-PTC", "kind": "city", "name": "Koti → Patancheru (NH-65)",
     "services": CITY, "stops": [
        ("koti", 0), ("nampally", 2.5), ("lakdikapul", 4), ("khairatabad", 5),
        ("punjagutta", 7), ("ameerpet", 9), ("sr_nagar", 10), ("erragadda", 11.5),
        ("bharat_nagar", 13), ("moosapet", 14), ("kukatpally", 16), ("kphb", 18),
        ("jntu", 19.5), ("miyapur", 23), ("chandanagar", 25), ("bhel", 28),
        ("patancheru", 32)]},
    {"id": "SEC-UPL", "kind": "city", "name": "Secunderabad → Uppal Depot",
     "services": CITY, "stops": [
        ("secunderabad", 0), ("alugaddabavi", 1.5), ("mettuguda", 2.5), ("tarnaka", 5),
        ("habsiguda", 7), ("ngri", 8), ("survey_of_india", 9), ("uppal_x_road", 10.5),
        ("uppal_depot", 12)]},
    {"id": "MGBS-WGL", "kind": "district", "name": "MGBS → Warangal (NH-163)",
     "services": ["palle_velugu", "express", "deluxe", "e_deluxe", "super_luxury", "rajadhani"],
     "stops": [
        ("mgbs", 0), ("amberpet", 6), ("uppal_x_road", 11), ("ghatkesar", 25),
        ("bibinagar", 38), ("bhongir", 48), ("aler", 72), ("jangaon", 85),
        ("raghunathpally", 98), ("station_ghanpur", 112), ("kazipet", 130),
        ("hanamkonda", 136), ("warangal", 142)]},
    {"id": "JBS-KNR", "kind": "district", "name": "JBS → Karimnagar (Rajiv Rahadari)",
     "note": "E-Super Luxury runs Karimnagar–JBS since Sep 2024",
     "services": ["palle_velugu", "express", "deluxe", "super_luxury", "e_super_luxury", "rajadhani"],
     "stops": [
        ("jbs", 0), ("alwal", 7), ("thumkunta", 22), ("shamirpet", 30), ("gajwel", 58),
        ("pragnapur", 62), ("kukunoorpally", 80), ("siddipet", 100), ("bejjanki", 122),
        ("thimmapur", 145), ("alugunoor", 152), ("karimnagar", 162)]},
    {"id": "MGBS-NLG", "kind": "district", "name": "MGBS → Nalgonda",
     "services": ["palle_velugu", "express", "deluxe", "e_deluxe"],
     "stops": [
        ("mgbs", 0), ("dilsukhnagar", 7), ("lb_nagar", 10), ("hayathnagar", 20),
        ("abdullapurmet", 27), ("choutuppal", 50), ("chityal", 63), ("narketpally", 75),
        ("nalgonda", 96)]},
    {"id": "MGBS-MBNR", "kind": "district", "name": "MGBS → Mahbubnagar (NH-44)",
     "services": ["palle_velugu", "express", "deluxe", "super_luxury"],
     "stops": [
        ("mgbs", 0), ("aramghar", 13), ("shamshabad", 25), ("kothur", 45),
        ("shadnagar", 55), ("balanagar_mbnr", 68), ("rajapur", 75), ("jadcherla", 82),
        ("mahbubnagar", 98)]},
    {"id": "JBS-NZB", "kind": "district", "name": "JBS → Nizamabad (NH-44)",
     "services": ["express", "deluxe", "super_luxury", "rajadhani"],
     "stops": [
        ("jbs", 0), ("bowenpally", 4), ("kompally", 14), ("medchal", 30), ("toopran", 50),
        ("ramayampet", 80), ("bhiknoor", 100), ("kamareddy", 110), ("dichpally", 150),
        ("nizamabad", 172)]},
    {"id": "MGBS-BDC", "kind": "district", "name": "MGBS → Bhadrachalam (via Khammam)",
     "services": ["express", "deluxe", "super_luxury", "rajadhani", "lahari_ac", "lahari_non_ac"],
     "stops": [
        ("mgbs", 0), ("lb_nagar", 10), ("choutuppal", 50), ("narketpally", 75),
        ("suryapet", 135), ("khammam", 195), ("kothagudem", 280), ("palvancha", 290),
        ("bhadrachalam", 315)]},

    # Hometown corridors on the Narketpally-Addanki highway (NH-565 section):
    # Nalgonda -> Madugulapally (toll plaza) -> Vemulapally -> Miryalaguda.
    # Nalgonda-Miryalaguda is about 40-44 km by road; per-stop km approximate.
    {"id": "MGBS-MLG", "kind": "district", "name": "MGBS → Miryalaguda (via Nalgonda)",
     "services": ["palle_velugu", "express", "deluxe", "super_luxury"],
     "stops": [
        ("mgbs", 0), ("dilsukhnagar", 7), ("lb_nagar", 10), ("hayathnagar", 20),
        ("abdullapurmet", 27), ("choutuppal", 50), ("chityal", 63), ("narketpally", 75),
        ("nalgonda", 96), ("madugulapally", 116), ("vemulapally", 128),
        ("miryalaguda", 138)]},
    {"id": "NLG-MLG", "kind": "district", "name": "Nalgonda → Miryalaguda",
     "note": "Return trip Miryalaguda → Nalgonda is NLG-MLG-R",
     "services": ["palle_velugu", "express"],
     "stops": [
        ("nalgonda", 0), ("madugulapally", 20), ("vemulapally", 32), ("miryalaguda", 42)]},

    {"id": "MGBS-VJA", "kind": "district", "name": "MGBS → Vijayawada (NH-65)",
     "note": "Interstate; km approximate. Mahalakshmi is not valid outside Telangana.",
     "services": ["super_luxury", "rajadhani", "e_garuda"], "stops": [
        ("mgbs", 0), ("lb_nagar", 10), ("choutuppal", 50), ("suryapet", 135), ("kodad", 175),
        ("vijayawada", 275)]},

    # --- Karnataka sample corridors (stop order from public maps; km approximate)
    {"id": "BLR-MYS", "kind": "district", "state": "KA", "name": "Majestic → Mysuru (KSRTC)",
     "note": "Sample KSRTC corridor on the Bengaluru-Mysuru road",
     "services": ["ksrtc_express", "ksrtc_rajahamsa", "ksrtc_airavat"], "stops": [
        ("kempegowda_bs", 0), ("kengeri", 15), ("bidadi", 33), ("ramanagara", 48),
        ("channapatna", 60), ("maddur", 80), ("mandya", 100), ("srirangapatna", 128),
        ("mysuru", 143)]},
    {"id": "BMTC-ECITY", "kind": "city", "state": "KA",
     "name": "Majestic → Electronic City (BMTC)",
     "note": "Sample BMTC city corridor via Hosur Road",
     "services": ["bmtc_ordinary", "bmtc_vajra"], "stops": [
        ("kempegowda_bs", 0), ("town_hall", 2.5), ("lalbagh", 5), ("dairy_circle", 7),
        ("madiwala", 9.5), ("silk_board", 11.5), ("bommanahalli", 13.5), ("hosa_road", 16),
        ("electronic_city", 19)]},

    # --- Andhra Pradesh sample corridor --------------------------------------
    {"id": "VJA-GNT", "kind": "district", "state": "AP", "name": "Vijayawada → Guntur (APSRTC)",
     "note": "Sample APSRTC corridor via Mangalagiri",
     "services": ["ap_palle_velugu", "ap_express", "ap_ultra_deluxe", "ap_super_luxury"],
     "stops": [
        ("vijayawada", 0), ("tadepalli", 7), ("mangalagiri", 14), ("kaza", 19),
        ("guntur", 33)]},
]


def _build_routes():
    """Add the return trip of every route: same stops reversed, km re-measured."""
    routes = []
    for r in BASE_ROUTES:
        total = r["stops"][-1][1]
        first, last = STOPS[r["stops"][0][0]][0], STOPS[r["stops"][-1][0]][0]
        r = dict(r, state=r.get("state", "TG"))
        forward = dict(r, reverse_id=r["id"] + "-R")
        back = dict(r, id=r["id"] + "-R", reverse_id=r["id"],
                    name=r["name"].replace(f"{first} → {last}", f"{last} → {first}"),
                    stops=[(s, round(total - km, 1)) for s, km in reversed(r["stops"])])
        routes += [forward, back]
    return routes


ROUTES = _build_routes()
ROUTES_BY_ID = {r["id"]: r for r in ROUTES}
DEFAULT_ROUTE = "R39"


def stop_ids(route):
    return [s for s, _ in route["stops"]]


def stop_name(stop_id):
    return STOPS[stop_id][0]


# ---------------------------------------------------------------------------
# 3. TICKET TYPES
# "free" types are ₹0 only on services where fares.SERVICES[...]["free_ok"] is
# True (Mahalakshmi rules); on other buses the app warns and offers full fare.
# ---------------------------------------------------------------------------
TICKET_TYPES = [
    {"id": "mahalakshmi", "label": "Mahalakshmi", "short": "MLX", "free": True,
     "te": "మహాలక్ష్మి", "hi": "महालक्ष्मी"},
    {"id": "senior", "label": "Senior Pass", "short": "SNR", "free": True,
     "te": "సీనియర్", "hi": "सीनियर"},
    {"id": "student", "label": "Student Pass", "short": "STU", "free": True,
     "te": "విద్యార్థి", "hi": "स्टूडेंट"},
    {"id": "full", "label": "Full Ticket", "short": "FUL", "free": False,
     "te": "ఫుల్ టికెట్", "hi": "फुल टिकट"},
    # Child ticket. Fare rule per bus category lives in fares.py; the app does
    # not check age/height - that stays the conductor's job.
    {"id": "half", "label": "Half Ticket", "short": "HLF", "free": False,
     "te": "హాఫ్ టికెట్", "hi": "हाफ टिकट"},
    # --- Special tickets (second row on screen). Prices: fares.FLAT_TICKETS /
    # MANUAL_TICKETS; excess = over-travel at the normal full fare.
    {"id": "t24", "label": "T-24 Non-AC", "short": "T24", "free": False, "group": "special",
     "te": "టీ-24 నాన్ ఏసీ", "hi": "टी-24 नॉन एसी"},
    {"id": "t24_ac", "label": "T-24 AC", "short": "T24A", "free": False, "group": "special",
     "te": "టీ-24 ఏసీ", "hi": "टी-24 एसी"},
    {"id": "upgrade", "label": "Pass Upgrade (Combi)", "short": "UPG", "free": False,
     "group": "special", "te": "పాస్ అప్‌గ్రేడ్", "hi": "पास अपग्रेड"},
    {"id": "luggage", "label": "Luggage / Parcel", "short": "LUG", "free": False,
     "group": "special", "te": "లగేజీ", "hi": "सामान"},
    {"id": "excess", "label": "Excess Fare", "short": "EXC", "free": False, "group": "special",
     "te": "అదనపు ఛార్జీ", "hi": "अतिरिक्त किराया"},
    {"id": "penalty", "label": "Penalty", "short": "PEN", "free": False, "group": "special",
     "te": "జరిమానా", "hi": "जुर्माना"},
]
for _t in TICKET_TYPES:
    _t.setdefault("group", "primary")
TYPES_BY_ID = {t["id"]: t for t in TICKET_TYPES}
TYPE_ORDER = [t["id"] for t in TICKET_TYPES]
MAX_PER_TYPE = 60  # a bus can't hold more than this of one ticket type

# ---------------------------------------------------------------------------
# 4. WORD LISTS  (written naturally here; nlu.py normalises them on load)
# ---------------------------------------------------------------------------
NUMBER_WORDS = {
    # English
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    # Romanised Telugu (counting + people-counting words)
    "oka": 1, "okati": 1, "okka": 1, "okaru": 1, "okkaru": 1,
    "rendu": 2, "randu": 2, "iddaru": 2,
    "moodu": 3, "mudu": 3, "mugguru": 3,
    "naalugu": 4, "nalugu": 4, "naluguru": 4, "naaluguru": 4,
    "aidu": 5, "ayidu": 5, "aiduguru": 5, "aidhu": 5,
    "aaru": 6, "aruguru": 6, "edu": 7, "eedu": 7, "enimidi": 8,
    "tommidi": 9, "padi": 10,
    # Telugu script
    "ఒక": 1, "ఒకటి": 1, "ఒక్క": 1, "ఒకరు": 1, "ఒక్కరు": 1,
    "రెండు": 2, "ఇద్దరు": 2, "మూడు": 3, "ముగ్గురు": 3,
    "నాలుగు": 4, "నలుగురు": 4, "ఐదు": 5, "అయిదు": 5, "ఐదుగురు": 5,
    "ఆరు": 6, "ఆరుగురు": 6, "ఏడు": 7, "ఎనిమిది": 8, "తొమ్మిది": 9, "పది": 10,
    # English numbers written in Telugu script (Chrome does this in te-IN)
    "వన్": 1, "టూ": 2, "త్రీ": 3, "ఫోర్": 4, "ఫైవ్": 5, "సిక్స్": 6,
    "సెవెన్": 7, "ఎయిట్": 8, "నైన్": 9, "టెన్": 10,
    # Romanised Hindi
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5,
    "chhe": 6, "chhah": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
    # Devanagari Hindi
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6,
    "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
    # English numbers written in Devanagari (Chrome does this in hi-IN)
    "वन": 1, "टू": 2, "थ्री": 3, "फोर": 4, "फाइव": 5, "सिक्स": 6, "सेवन": 7,
    "एट": 8, "नाइन": 9, "टेन": 10,
}

# Sound-alikes Chrome writes instead of a number. They only count as a number
# when the very next word is a ticket word ("to Mahalakshmi" = 2 Mahalakshmi,
# but "Koti to Sun City" keeps "to" as a connector).
NUMBER_HOMOPHONES = {"to": 2, "too": 2, "tu": 2, "for": 4, "fore": 4, "won": 1,
                     "a": 1, "an": 1}

TICKET_WORDS = {
    "mahalakshmi": [
        "mahalakshmi", "maha lakshmi", "mahalaxmi", "mahalakshmis", "ladies", "lady",
        "woman", "women", "free", "mahila", "mahilalu", "aadavallu", "adavallu",
        "aadavaallu", "మహాలక్ష్మి", "మహాలక్ష్మీ", "మహా లక్ష్మి", "లేడీస్", "లేడీ",
        "ఆడవాళ్ళు", "ఆడవాళ్లు", "మహిళలు", "మహిళ", "ఫ్రీ",
        "महालक्ष्मी", "महा लक्ष्मी", "महिला", "महिलाएं", "लेडीज", "लेडी", "फ्री",
        "मुफ्त", "औरत",
        # The same free scheme in other states: Karnataka "Shakti",
        # Andhra Pradesh "Stree Shakti".
        "shakti", "shakthi", "sakthi", "stree shakti", "sthree shakti", "stree shakthi",
        "sthree shakthi", "శక్తి", "స్త్రీ శక్తి", "शक्ति", "स्त्री शक्ति",
        "ಶಕ್ತಿ", "ಸ್ತ್ರೀ ಶಕ್ತಿ"],
    "senior": [
        "senior", "seniors", "senior citizen", "senior citizens", "senior pass",
        "old age", "సీనియర్", "సీనియర్లు", "సీనియర్ సిటిజన్", "వృద్ధులు", "వృద్ధుడు",
        "सीनियर", "सीनियर सिटीजन", "बुजुर्ग", "concession", "senior concession"],
    "student": [
        "student", "students", "student pass", "విద్యార్థి", "విద్యార్థులు",
        "స్టూడెంట్", "స్టూడెంట్స్", "छात्र", "छात्रा", "स्टूडेंट", "विद्यार्थी"],
    "full": [
        "full", "fullu", "full fare", "general", "normal", "paid", "adult", "gents",
        "ఫుల్", "జనరల్", "జెంట్స్", "फुल", "जनरल", "पूरा", "जेंट्स"],
    # Half Ticket (child). Exact words only - "off"/"of" are NOT here (see
    # HALF_SOUNDALIKES). Girl-only words (बच्ची, ammayi) are left out on purpose:
    # a girl may be a Mahalakshmi passenger, so the conductor must say which.
    "half": [
        "half", "half ticket", "half tickets", "halves", "haaf", "half tikat",
        "child", "children", "child ticket", "kid", "kids",
        "pillalu", "pilladu", "pillodu", "హాఫ్", "హాఫ్ టికెట్", "హాఫ్ టికెట్లు",
        "చైల్డ్", "పిల్లలు", "పిల్లాడు",
        "baccha", "bachcha", "bacche", "bachche", "bacchon", "bachchon",
        "हाफ", "हाफ टिकट", "हाफ टिकिट", "बच्चा", "बच्चे", "बच्चों", "चाइल्ड"],
    "t24": ["t24", "t 24", "t-24", "t twenty four", "day pass", "day ticket", "travel as you like",
            "టీ 24", "టి 24", "టీ ట్వంటీ ఫోర్", "डे पास", "टी 24"],
    "t24_ac": ["t24 ac", "t 24 ac", "t-24 ac", "ac t24", "ac t 24", "ac day pass",
               "టీ 24 ఏసీ", "టి 24 ఏసీ", "टी 24 एसी"],
    "upgrade": ["upgrade", "pass upgrade", "combi", "combi ticket", "combination ticket",
                "అప్‌గ్రేడ్", "కాంబి", "కాంబి టికెట్", "अपग्रेड", "कॉम्बी"],
    "luggage": ["luggage", "parcel", "parcels", "baggage", "bag", "bags", "samanu", "saamaanu",
                "లగేజ్", "లగేజీ", "సామాను", "పార్సిల్", "सामान", "लगेज", "पार्सल"],
    "excess": ["excess", "excess fare", "over travel", "extra fare", "ఎక్సెస్", "అదనపు ఛార్జీ",
               "एक्सेस", "अतिरिक्त किराया"],
    "penalty": ["penalty", "fine", "penalty ticket", "జరిమానా", "పెనాల్టీ", "जुर्माना", "पेनल्टी"],
}

COMMAND_WORDS = {
    "confirm": ["ok", "okay", "okey", "yes", "print", "print it", "confirm", "done",
                "sare", "sari", "avunu", "haan", "han", "haa", "theek hai", "thik hai",
                "theek", "సరే", "సరి", "అవును", "ఓకే", "ప్రింట్", "ठीक है", "ठीक",
                "हां", "हाँ", "ओके", "प्रिंट"],
    "reject": ["no", "nope", "discard", "wrong", "vaddu", "nahi", "nahin", "galat",
               "వద్దు", "తప్పు", "नहीं", "नही", "गलत"],
    "cancel": ["cancel", "cancel last", "cancel ticket", "raddu", "radd", "రద్దు",
               "క్యాన్సిల్", "कैंसल", "रद्द"],
    "summary": ["summary", "total", "lekka", "hisaab", "hisab", "report",
                "లెక్క", "సమ్మరీ", "हिसाब", "समरी"],
}
COMMAND_PRIORITY = ["cancel", "summary", "reject", "confirm"]

# Voice control words (checked only at the START of a sentence, so they never
# clash with stop names):  "switch route to 219", "service Metro Express",
# "log delay 10 minutes", "report breakdown".
SWITCH_LEAD_WORDS = ["switch", "change", "set", "select", "maarchu", "badlo"]
ROUTE_WORDS = ["route", "root", "routes", "రూట్", "రూటు", "रूट"]
SERVICE_TRIGGER_WORDS = ["service", "services", "category", "సర్వీస్", "सर्विस"]
SWITCH_FILLERS = ["to", "number", "no", "num", "ki", "ku", "కి", "కు", "నంబర్", "नंबर", "पर"]
SERVICE_WORDS = {   # what a conductor may call each bus category
    "city_ordinary": ["city ordinary", "ordinary", "city", "ఆర్డినరీ", "सिटी ऑर्डिनरी", "ऑर्डिनरी"],
    "metro_express": ["metro express", "metro", "మెట్రో ఎక్స్‌ప్రెస్", "మెట్రో", "मेट्रो एक्सप्रेस", "मेट्रो"],
    "e_express": ["e express", "electric express", "ఈ ఎక్స్‌ప్రెస్"],
    "e_metro_ac": ["e metro ac", "electric ac", "e metro"],
    "metro_deluxe": ["metro deluxe", "మెట్రో డీలక్స్", "मेट्रो डीलक्स"],
    "metro_luxury_ac": ["metro luxury", "metro luxury ac", "luxury ac", "metro ac", "ac metro",
                        "మెట్రో లగ్జరీ", "मेट्रो लग्जरी"],
    "e_garuda": ["garuda", "e garuda", "egaruda", "గరుడ", "गरुड़"],
    "palle_velugu": ["palle velugu", "pallevelugu", "palle", "పల్లె వెలుగు", "पल्ले वेलुगु"],
    "express": ["express", "ఎక్స్‌ప్రెస్", "एक्सप्रेस"],
    "deluxe": ["deluxe", "డీలక్స్", "डीलक्स"],
    "e_deluxe": ["e deluxe", "electric deluxe"],
    "super_luxury": ["super luxury", "superluxury", "సూపర్ లగ్జరీ", "सुपर लग्जरी"],
    "e_super_luxury": ["e super luxury", "electric super luxury"],
    "rajadhani": ["rajadhani", "రాజధాని", "राजधानी"],
    "lahari_ac": ["lahari ac", "lahari ac sleeper"],
    "lahari_non_ac": ["lahari non ac", "lahari", "lahari non ac sleeper"],
    "pushpak_ac": ["pushpak", "pushpak ac", "airport bus", "పుష్పక్", "पुष्पक"],
    "bmtc_ordinary": ["bmtc ordinary", "bmtc"], "bmtc_vajra": ["vajra", "bmtc vajra"],
    "ksrtc_express": ["ksrtc express", "ksrtc"], "ksrtc_rajahamsa": ["rajahamsa"],
    "ksrtc_airavat": ["airavat"],
    "ap_palle_velugu": ["apsrtc palle velugu"], "ap_express": ["apsrtc express"],
    "ap_ultra_deluxe": ["ultra deluxe"], "ap_super_luxury": ["apsrtc super luxury"],
}

# Depot log: start a sentence with one of these to record a bus alert.
LOG_TRIGGER_WORDS = ["log", "depot", "alert", "report", "లాగ్", "డిపో", "రిపోర్ట్",
                     "लॉग", "डिपो", "रिपोर्ट"]
LOG_KIND_WORDS = {
    "delay": ["delay", "delayed", "late", "traffic", "jam", "aalasyam", "ఆలస్యం", "లేట్",
              "ట్రాఫిక్", "देरी", "लेट", "ट्रैफिक"],
    "breakdown": ["breakdown", "break down", "broke", "puncture", "tyre", "tire", "engine",
                  "brake", "brakes", "overheat", "overheating", "accident", "battery",
                  "బ్రేక్‌డౌన్", "పంక్చర్", "టైర్", "ఇంజిన్", "బ్రేక్", "ब्रेकडाउन", "पंक्चर",
                  "टायर", "इंजन", "ब्रेक"],
    "condition": ["ac", "fan", "door", "wiper", "light", "lights", "seat", "seats", "window",
                  "leak", "dirty", "clean", "cleaning", "glass", "mirror", "horn",
                  "డోర్", "సీట్", "ఫ్యాన్", "లైట్", "दरवाजा", "सीट", "पंखा", "लाइट"],
}
MINUTE_WORDS = ["minutes", "minute", "mins", "min", "nimishalu", "నిమిషాలు", "నిమిషాల",
                "मिनट"]

# Small words that carry no meaning on their own (split stop names apart).
# Words that mean "scrap what I just said": "one half, no, one full".
CORRECTION_WORDS = ["no", "not", "sorry", "correction", "wait", "vaddu", "kaadu", "kadu",
                    "nahi", "nahin", "galat", "వద్దు", "కాదు", "नहीं", "नही", "गलत"]

# Speech-to-text often writes "half" as "off"/"of". Right after a number these
# are NOT accepted as Half Ticket - the app asks the conductor instead.
HALF_SOUNDALIKES = ["off", "of", "aaf", "ऑफ", "ఆఫ్"]

FILLER_WORDS = [
    "ticket", "tickets", "tikat", "pass", "fare", "from", "to", "ki", "ku", "ko",
    "se", "tak", "nunchi", "nundi", "varaku", "and", "aur", "mariyu", "please",
    "ivvandi", "kavali", "dijiye", "chahiye", "the", "a", "an",
    "టికెట్", "టికెట్లు", "టికెట్స్", "టిక్కెట్", "నుంచి", "నుండి", "వరకు", "కి",
    "కు", "మరియు", "ఇవ్వండి", "కావాలి",
    "टिकट", "टिकटें", "से", "तक", "को", "और", "दीजिए", "चाहिए",
]
# Words that mark the BOARDING stop: "from Koti", "Koti nunchi", "कोठी से"
FROM_BEFORE = {"from"}
FROM_AFTER = {"nunchi", "nundi", "se", "నుంచి", "నుండి", "से"}

# Telugu case endings stuck onto names: కోఠికి, మెహదీపట్నంకు, సీనియర్లు
SUFFIXES = ["నుంచి", "నుండి", "వరకు", "నికి", "కి", "కు", "కీ", "లో", "లు", "ki", "ku"]


def public_routes():
    """Shape used by GET /api/routes."""
    return [{"id": r["id"], "name": r["name"], "kind": r["kind"], "reverse_id": r["reverse_id"],
             "state": r["state"],
             "services": r["services"], "note": r.get("note", ""),
             "stops": [{"id": s, "name": STOPS[s][0], "te": STOPS[s][1], "hi": STOPS[s][2], "km": km}
                       for s, km in r["stops"]]}
            for r in ROUTES]
