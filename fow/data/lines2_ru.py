"""The Red Army's words for what came later: a leader who blunders and what his men say of him behind his
back, a tank crew on the TPU as the machine is hit, a landing from the sea, comrades looking after each
other, and a man asking for bread, water or two hours' sleep.

Romanised as in lines_ru.py, each line with the English a wartime film would put under it.  {n} in the
about_leader lines is the leader's surname and stays in the nominative; the repute lines are hearsay about
'him'.  The v_ keys are tankists' talk: mekhanik, navodchik, zaryazhayushchiy, komandir.
"""
from __future__ import annotations

LINES = {"ru": {
    # ------------------------------------------------------------------ a leader, and what his men make of him
    "lead_frontal": [
        ("Vstat'! Pryamo na nikh! Za mnoy!", "Up! Straight at them! Follow me!"),
        ("Plevat' na pulemyot - vperyod!", "Never mind the gun - forward!"),
        ("Podnyalis'! V lob, razom!", "On your feet! Head-on, all together!"),
        ("Nechego obkhodit'! Pryamo, begom!", "No going round! Straight in, at the double!"),
    ],
    "lead_freeze": [
        ("Lezhat'! Prosto... lezhat'!", "Stay down! Just... stay down!"),
        ("Zhdyom. Zhdyom prikaza.", "Wait. We wait for orders."),
        ("Nikomu ne dvigat'sya!", "Nobody move!"),
        ("Pogodi... day podumat'...", "Hold on... let me think..."),
    ],
    "lead_bolt": [
        ("Nazad! Vse nazad, komu govoryu!", "Back! Everybody back, I said!"),
        ("Zdes' nel'zya - ukhodim!", "We can't stay here - get out!"),
        ("Otkhodim! Brosay vsyo, otkhodim!", "Pull back! Drop everything, pull back!"),
        ("Ne uderzhim! Begom otsyuda!", "We can't hold! Out of here at the double!"),
    ],
    "lead_bunch": [
        ("Somknis'! Vse ko mne, blizhe!", "Close up! All of you on me, closer!"),
        ("Derzhat'sya vmeste! Vozle menya!", "Keep together! Round me!"),
        ("Ne raspolzat'sya - ryadom so mnoy!", "Don't spread out - stay by me!"),
        ("Kuchney! Chtob ya vsekh <videl|videla>!", "Tighter! Where I can see all of you!"),
    ],
    "men_doubt": [
        ("{On|Ona} nas vsekh polozhit.", "{He|She}'ll get us all killed."),
        ("Kto {emu|ey} otdelenie dal?", "Who gave {him|her} a section?"),
        ("Eshchyo raz tak - i ya ne vstanu.", "Once more like that and I'm not getting up."),
        ("{Sam|Sama} ne znaet, chto delaet.", "{He|She} doesn't know what {he|she}'s doing."),
        ("S takim komandirom i frits ne nuzhen.", "With a leader like that, who needs Fritz."),
        ("Rebyat zazrya {polozhil|polozhila}. Zazrya.", "{He|She} spent the lads for nothing. Nothing."),
    ],
    "men_trust": [
        ("Delo svoyo znaet.", "{He|She} knows {his|her} business."),
        ("Derzhis' {ego|eyo}. Vyvedet.", "Stick with {him|her}. {He|She}'ll see us through."),
        ("<Govoril|Govorila> zhe - obvedyot storonoy.", "Told you {he|she}'d take us round it."),
        ("Berezhyot lyudey. Eto redkost'.", "{He|She}'s careful with {his|her} men. That's rare."),
        ("Za {takim|takoy} mozhno idti.", "A man can follow one like that."),
    ],
    "o_halfhearted": [
        ("Poprobuem. Raz nado.", "We'll try it. If we must."),
        ("Est'. ...Seychas - eto pryamo seychas?", "Yes, sir. ...Now - you mean right now?"),
        ("Poydyom. Mnogogo ne zhdite.", "We'll go. Don't expect much."),
        ("Est'... lyudey tol'ko malo ostalos'.", "Yes, sir... only there's few men left."),
        ("Slushayus'. Kak poluchitsya.", "Very good. As best it turns out."),
    ],
    "about_leader_fine": [
        ("{n}? Luchshe net. Esli kto nas vytashchit - to {on|ona}.", "{n}? Best there is. If anybody gets us out, {he|she} will."),
        ("Za {takim|takoy}, kak {n}, ya kuda ugodno. Zrya lyudey ne kladyot.",
         "{A man|One} like {n} I'd follow anywhere. {He|She} doesn't spend us for nothing."),
        ("{n} - komandir ot Boga. S {nim|ney} spokoyno.", "{n} is a God-given leader. You feel easy with {him|her}."),
        ("{n} {sam pervyy|sama pervaya} lezet i nas berezhyot. Takikh malo.",
         "{n} goes first {himself|herself} and looks after us. There are few like that."),
        ("{n}? {Otets rodnoy|Mat' rodnaya}. Tol'ko {emu|ey} ne govori.", "{n}? Like a {father|mother}. Only don't tell {him|her}."),
    ],
    "about_leader_ok": [
        ("{n} - nichego {muzhik|komandir}. Delo znaet, zrya ne riskuet.",
         "{n}'s all right. Knows {his|her} job, takes no needless chances."),
        ("{n}? Sgoditsya. Byvali i khuzhe.", "{n}? {He|She}'ll do. I've had worse."),
        ("{n} kak {n}. {Ne geroy, no i ne durak|Ne geroinya, no i ne dura}.", "{n} is {n}. No hero, but no fool either."),
        ("{n} krichit mnogo, a po delu - {tolkovyy|tolkovaya}.", "{n} shouts a lot, but when it counts {he|she}'s sound."),
        ("Zhalovat'sya grekh. {n} svoyo delo delaet.", "No call to complain. {n} does {his|her} job."),
    ],
    "about_leader_bad": [
        ("{n} nas vsekh pogubit. Tol'ko ty molchi.", "{n}'s going to get us all killed. Keep that to yourself."),
        ("Sprosi tekh, kogo {n} uzhe {poteryal|poteryala}.", "Ask the ones {n} has already lost."),
        ("Boyus' ya, kogda {n} komanduet. Chestno.", "I'm afraid when {n} gives the orders. Honestly."),
        ("{n}? Luchshe ne sprashivay. Tikho skazhu: beda.", "{n}? Better not ask. I'll say it quietly: trouble."),
        ("Poka {n} nad nami - dolgo ne prozhivyom.", "While {n} is over us we won't live long."),
    ],
    "about_leader_overpromoted": [
        ("{n} {byl|byla} khoroshiy efreytor. Tam by {ego|eyo} i ostavit'.",
         "{n} was a good lance-corporal. They should have left {him|her} one."),
        ("{n} na kartu glyadit, kak v kitayskuyu gramotu.", "{n} looks at the map as if it were Chinese."),
        ("Ryadovym {n} {byl|byla} oryol. A otdelenie - ne po plechu.",
         "As a private {n} was an eagle. A section's too much for {him|her}."),
        ("{n} staraetsya. Da ne tyanet.", "{n} tries. {He|She} just isn't up to it."),
    ],
    "about_leader_appointee": [
        ("{n} kogo-to v shtabe znaet. Tak nas i {poluchil|poluchila}.", "{n} knows somebody at staff. That's how {he|she} got us."),
        ("Mesyats nazad {n} pisarem {sidel|sidela}. Vidno srazu.", "A month ago {n} sat as a clerk. You can tell."),
        ("{n} iz tylovykh. Porokha ne {nyukhal|nyukhala}.", "{n} is from the rear. Never smelled powder."),
        ("Po znakomstvu {n} syuda {popal|popala}, ne po zaslugam.", "{n} got here by connections, not merit."),
    ],
    "about_leader_coward": [
        ("Zametil? {n} nikogda ne tam, gde strelyayut.", "You notice {n} is never where the firing is?"),
        ("Pervyy vystrel - {n} {pervyy lyog i posledniy vstal|pervaya legla i poslednyaya vstala}.",
         "First shot - {n} is first down and last up."),
        ("{n} iz voronki komanduet. Golos slyshno, {samogo|samoy} net.",
         "{n} commands from a shell-hole. You hear the voice, never see the {man|woman}."),
        ("Kak ataka - u {n} to zhivot, to svyaz'.", "Come an attack, {n} has a bad stomach, or a message to send."),
    ],
    "about_leader_drunk": [
        ("Ponyukhay, chem ot {nego|neyo} neset, prezhde chem idti. {n} p'yot.",
         "Smell {his|her} breath before you follow {him|her}. {n} drinks."),
        ("U {nego|neyo} vo flyage ne voda. {n} - vse znayut.", "That's not water in {his|her} flask. {n} - everybody knows."),
        ("{n} nashi sto gramm {sam|sama} vypivaet. Za vsyo otdelenie.",
         "{n} drinks our hundred grams {himself|herself}. For the whole section."),
        ("K vecheru {n} uzhe lyka ne vyazhet.", "By evening {n} can't string two words together."),
    ],
    "about_leader_martinet": [
        ("Pered atakoy {n} {velel|velela} pugovitsy chistit'. Po ustavu i polozhit.",
         "Before the attack {n} had us polishing buttons. {He|She}'ll bury us by the book."),
        ("Dlya {nego|neyo} ustav, a ne mestnost'. {Takoy|Takaya} {n}.", "For {him|her} it's the manual, not the ground. That's {n}."),
        ("{n} za podvorotnichok naryad dayot. Pod obstrelom.",
         "{n} hands out fatigues for a dirty collar. Under shellfire."),
        ("{n} stroevuyu lyubit. Voevat' - ne ochen'.", "{n} loves drill. Fighting, not so much."),
    ],
    "about_leader_glory": [
        ("{n} orden khochet. A my - {ego|eyo} doroga k ordenu.", "{n} wants a medal. We're how {he|she} gets it."),
        ("Na vsyo nas vyzyvaet {n}. Tol'ko {pervym ne on|pervoy ne ona} idyot.",
         "{n} volunteers us for everything. {He|She}'s not the one who goes first."),
        ("{n} dokladyvaet krasivo. Nashey krov'yu.", "{n} writes a fine report. In our blood."),
        ("{Emu|Ey} zvyozdochku, nam - kholmik. Vot i {ves'|vsya} {n}.", "A star for {him|her}, a mound for us. That's {n} for you."),
    ],
    "about_leader_cynic": [
        ("Vse oni odinakovye. {Emu|Ey} prikazhut, a umirat' nam.",
         "They're all the same. {He|She}'ll do as {he|she}'s told and we'll do the dying."),
        ("{n}, ne {n} - kakaya raznitsa. Pekhota vsyo ravno lyazhet.",
         "{n} or not {n} - what's the difference. The infantry goes under anyway."),
        ("Komandiry menyayutsya. Okop tot zhe.", "Leaders change. The trench stays the same."),
        ("Khoroshikh ubivayut pervymi. Delay vyvody.", "The good ones get killed first. Draw your conclusions."),
        ("Sprosi cherez nedelyu. Esli budet kogo.", "Ask me in a week. If there's anyone to ask."),
    ],
    "repute_natural": [
        ("Govoryat, luchshiy strelok v rote. A {sam|sama} ob etom ni slova.",
         "They say {he|she}'s the best shot in the company, and never a word about it."),
        ("Pro {nego|neyo} uzhe bayki khodyat. Pochti vse - pravda.",
         "The section tells stories about {him|her} already. Most are true."),
        ("Soldat ot Boga, govoryat. A {tikhiy|tikhaya}, ne skazhesh'.", "A born soldier, they say. Quiet, you'd never guess."),
        ("V rote govoryat: gde {on|ona} - tam poryadok.", "The company says: where {he|she} is, things go right."),
    ],
    "repute_dud": [
        ("{Ego|Eyo} derzhat tam, gde {on|ona} nikomu ne navredit.", "They keep {him|her} where {he|she} can't hurt anybody."),
        ("Govoryat, v pervom boyu {zazhmurilsya|zazhmurilas'} - i do sikh por tak.",
         "They say {he|she} shut {his|her} eyes in {his|her} first fight and hasn't opened them since."),
        ("Otdelenie za {nego|neyo} voyuet. Privykli.", "The section does {his|her} fighting for {him|her}. They're used to it."),
        ("Vintovku nosit ispravno. Strelyat' - ne videli.", "{He|She} carries {his|her} rifle well enough. Nobody's seen {him|her} fire it."),
    ],
    "repute_leader": [
        ("{Ego|Eyo} lyudi za {nim|ney} v ogon' i v vodu.", "{His|Her} men would follow {him|her} through fire and water."),
        ("Govoryat, u {nego|neyo} poter' men'she vsekh v batal'one.",
         "They say {his|her} section has lost fewer men than any in the battalion."),
        ("K {nemu|ney} v otdelenie prosyatsya. Sami.", "Men ask to be put in {his|her} section. Of their own accord."),
        ("Slovo skazhet - i vse podnimayutsya.", "{He|She} says the word and they all get up."),
    ],
    "repute_hopeless": [
        ("Svoi {emu|ey} ne veryat. Vidno, kak medlenno vstayut.",
         "{His|Her} own men don't trust {him|her}. You can see it in how slowly they get up."),
        ("U otdeleniya dlya {nego|neyo} est' prozvishche. Ne v glaza.", "The section has a name for {him|her}. Not to {his|her} face."),
        ("Govoryat, ot {nego|neyo} uzhe dvoe perevelis'.", "They say two have already transferred away from {him|her}."),
        ("Prikazyvaet - a oni drug na druga glyadyat.", "{He|She} gives an order and they look at each other."),
    ],
    "repute_killer": [
        ("Na {ego|eyo} schetu bol'she, chem u lyubogo zdes'. Nikto ne sprashivaet.",
         "{He|She} has more to {his|her} name than anyone here. Nobody asks {him|her} about it."),
        ("Govoryat, schyot {on brosil|ona brosila} vesti posle Rzheva.", "They say {he|she} stopped keeping count after Rzhev."),
        ("Glaza u {nego|neyo} pustye. Mnogo {polozhil|polozhila}, govoryat.", "{His|Her} eyes are empty. {He|She}'s put a lot of them down, they say."),
        ("S {nim|ney} ne shutyat. Znayut, skol'ko za {nim|ney}.", "Nobody jokes with {him|her}. They know what's behind {him|her}."),
    ],
    # ------------------------------------------------------------------ a tank's crew, on the TPU
    "v_stall": [
        ("Zaglokhla! Zavozhu snova!", "She's stalled! Starting her again!"),
        ("Dvigatel' zagloh! Seychas, seychas!", "Engine's stalled! One moment, one moment!"),
        ("Stala, rodimaya! Vozdukhom zavozhu!", "She's stopped, the old girl! Starting on air!"),
    ],
    "v_gun_runback": [
        ("Stvol ne nakatilsya! Pushke konets!", "The barrel hasn't run out again! The gun's finished!"),
        ("Otkat - i ne vernulas'! Vsyo, bez pushki!", "She recoiled and stayed back! That's it, no gun!"),
        ("Nakatnik probit! Orudie vstalo!", "The recuperator's holed! The gun's stuck!"),
    ],
    "v_track_out_l": [
        ("Levuyu gusenitsu sbilo! Stoim!", "Left track's shot off! We're stopped!"),
        ("Levaya gusenitsa porvana! Ni s mesta!", "Left track's broken! We can't move!"),
        ("Razulis' na levuyu! Stoim!", "We've lost the left shoe! Stopped!"),
    ],
    "v_track_out_r": [
        ("Pravuyu gusenitsu sbilo! Stoim!", "Right track's shot off! We're stopped!"),
        ("Pravaya gusenitsa porvana! Ni s mesta!", "Right track's broken! We can't move!"),
        ("Razulis' na pravuyu! Stoim!", "We've lost the right shoe! Stopped!"),
    ],
    "v_track_out": [
        ("Gusenitsu sbilo! Stoim!", "Track's shot off! We're stopped!"),
        ("Gusenitsa porvana! Nikuda ne edem!", "Track's broken! We're not going anywhere!"),
        ("Razulis'! Mashina ne idyot!", "We've thrown the track! She won't go!"),
    ],
    "v_track_hit": [
        ("V khodovuyu popalo - tyanet v storonu!", "Running gear's hit - she's pulling to one side!"),
        ("Katok razbit! Volochyom!", "A road wheel's smashed! We're dragging!"),
        ("Lenivets povrezhdyon - ele polzyom!", "The idler's damaged - we're barely crawling!"),
    ],
    "v_engine_out": [
        ("Dvigatelyu konets!", "Engine's gone!"),
        ("Motor razbit! Stoim!", "Motor's smashed! We're stopped!"),
        ("Vsyo, dizel' nakrylsya!", "That's it, the diesel's done for!"),
    ],
    "v_engine_hit": [
        ("V motor popalo - troit!", "Engine's hit - she's missing!"),
        ("Dvigatel' povrezhdyon! Tyanet plokho!", "Engine's damaged! She's pulling badly!"),
        ("Dizel' stuchit! Oboroty padayut!", "The diesel's knocking! Revs are dropping!"),
    ],
    "v_trans_out": [
        ("Korobku razbilo - ne idyot!", "Gearbox is smashed - she won't move!"),
        ("Transmissii konets! Stoim!", "Transmission's finished! We're stopped!"),
        ("Friktsion razbit! Mashina mertvaya!", "The clutch is smashed! She's dead!"),
    ],
    "v_trans_hit": [
        ("Korobku zaelo na pervoy!", "Gearbox is jammed in first!"),
        ("Peredacha ne vklyuchaetsya!", "She won't change gear!"),
        ("Rychag zaklinilo! Polzyom na nizshey!", "The lever's jammed! Crawling in low!"),
    ],
    "v_rad_out": [
        ("Radiator probit - zakipim na khodu!", "Radiator's holed - she'll boil if we drive!"),
        ("Radiatoru konets! Daleko ne uydyom!", "Radiator's done for! We won't get far!"),
        ("Vsya voda vytekla! Dvigatel' sozhzhyom!", "All the water's run out! We'll burn the engine!"),
    ],
    "v_rad_hit": [
        ("Vodu teryaem!", "We're losing water!"),
        ("Radiator techyot!", "Radiator's leaking!"),
        ("Voda ukhodit! Temperatura rastyot!", "Water's going! Temperature's climbing!"),
    ],
    "v_gun_out": [
        ("Orudie razbito!", "The gun's knocked out!"),
        ("Pushku vyvelo iz stroya!", "The gun's out of action!"),
        ("Stvol probit! Strelyat' nechem!", "The barrel's holed! Nothing to shoot with!"),
    ],
    "v_gun_hit": [
        ("Pushka povrezhdena - otkat ne tot!", "Gun's damaged - the recoil's all wrong!"),
        ("Orudie b'yot krivo! Otkatnik techyot!", "The gun's firing off! The buffer's leaking!"),
        ("Zatvor tugo idyot! Pushku zadelo!", "The breech is stiff! The gun's been hit!"),
    ],
    "v_turret_out": [
        ("Bashnyu zaklinilo!", "Turret's jammed!"),
        ("Bashnya ne povorachivaetsya!", "The turret won't turn!"),
        ("Zaklinilo bashnyu! Namertvo!", "The turret's jammed! Solid!"),
    ],
    "v_turret_hit": [
        ("Pogon zaelo - kruchu vruchnuyu!", "Ring's fouled - cranking by hand!"),
        ("Bashnya tugo idyot! Rukoy vorochayu!", "The turret's stiff! Turning it by hand!"),
        ("V pogon popalo! Ele povorachivayu!", "Hit on the ring! I can barely traverse!"),
    ],
    "v_traverse": [
        ("Povorot ne rabotaet - kruchu rukoy!", "Traverse is dead - cranking by hand!"),
        ("Motor povorota sdokh! Vruchnuyu!", "The traverse motor's dead! By hand!"),
        ("Elektroprivod otkazal! Verchu makhovik!", "The power traverse has failed! On the handwheel!"),
    ],
    "v_sight_out": [
        ("Pritsel razbit - navozhu po stvolu!", "Sight's smashed - I'm laying over the barrel!"),
        ("Pritsela net! Tselyus' cherez stvol!", "No sight! Aiming through the barrel!"),
        ("Optiku vybilo! Navozhu na glaz!", "The sight's shot out! Laying by eye!"),
    ],
    "v_sight_hit": [
        ("Pritsel tresnul!", "Sight's cracked!"),
        ("V pritsele treshchina! Plokho vizhu!", "A crack in the sight! I can't see well!"),
        ("Pritsel sbilo! Beru popravku!", "The sight's knocked off! Allowing for it!"),
    ],
    "v_optics_out": [
        ("Tripleksy vybilo - nichego ne vizhu!", "Vision blocks are gone - I can't see a thing!"),
        ("Pribory razbity! Sizhu kak <slepoy|slepaya>!", "The periscopes are smashed! I'm blind in here!"),
        ("Smotret' nechem! Otkryvayu lyuk!", "Nothing to see through! Opening the hatch!"),
    ],
    "v_optics_hit": [
        ("Tripleks tresnul!", "Vision block's cracked!"),
        ("Pribor razbilo! Odin ostalsya!", "A periscope's smashed! One left!"),
        ("Shchel' zabilo! Vizhu polovinu!", "The slit's fouled! I see half!"),
    ],
    "v_radio_out": [
        ("Ratsiya molchit!", "Radio's dead!"),
        ("Ratsii konets! Svyazi net!", "The radio's finished! No contact!"),
        ("Radiostantsiyu razbilo!", "The wireless set's smashed!"),
    ],
    "v_radio_hit": [
        ("Antennu sbilo!", "The aerial's gone!"),
        ("Antenny net! Ele slyshu!", "No aerial! I can barely hear!"),
        ("Shtyr' srezalo! Svyaz' propadaet!", "The rod's sheared off! We're losing contact!"),
    ],
    "v_fuel": [
        ("Bak probit - solyarkoy neset!", "Fuel tank's holed - I can smell diesel!"),
        ("Toplivo techyot! Bak probilo!", "Fuel's leaking! The tank's holed!"),
        ("Solyarka po dnishchu l'yotsya!", "Diesel's running over the floor!"),
    ],
    "v_ammo": [
        ("V boeukladku popalo!", "Hit in the racks!"),
        ("Po snaryadam udarilo!", "That one hit the shells!"),
        ("Ukladku zadelo! Molis'!", "The racks are hit! Say your prayers!"),
    ],
    "v_mg_out": [
        ("Pulemyot vyshel iz stroya!", "Machine gun's out!"),
        ("Degtyaryov molchit! Razbilo!", "The Degtyaryov's silent! Smashed!"),
        ("Kursovoy pulemyot razbit!", "The hull gun's smashed!"),
    ],
    "v_burning": [
        ("Gorim! Vse iz mashiny! Zhivo!", "We're burning! Everybody out! Quick!"),
        ("Gorim, bratsy! Naruzhu! Naruzhu!", "We're on fire, brothers! Out! Out!"),
        ("Ogon' v mashine! Brosay vsyo, prygay!", "Fire in the tank! Drop everything, jump!"),
    ],
    "v_fire_engine": [
        ("Pozhar v motornom!", "Fire in the engine compartment!"),
        ("Dvigatel' gorit!", "The engine's alight!"),
        ("Iz motornogo plamya!", "Flames from the engine bay!"),
    ],
    "v_fire_fuel": [
        ("Toplivo gorit!", "Fuel's alight!"),
        ("Solyarka zanyalas'!", "The diesel's caught!"),
        ("Baki goryat!", "The tanks are burning!"),
    ],
    "v_fire_racks": [
        ("Ukladka dymit!", "The racks are smouldering!"),
        ("Gil'zy tleyut! Seychas rvanyot!", "The cases are smouldering! She'll go up!"),
        ("Dym iz boeukladki!", "Smoke from the racks!"),
    ],
    "v_fire_deck": [
        ("Na korme gorim!", "We're alight on the back deck!"),
        ("Korma v ogne!", "The stern's on fire!"),
        ("Brezent na korme gorit!", "The tarpaulin on the deck's burning!"),
    ],
    "v_fire": [
        ("Pozhar!", "Fire!"),
        ("Gorit! Ognetushitel'!", "It's burning! The extinguisher!"),
        ("Ogon' v mashine!", "Fire in the tank!"),
    ],
    "v_fire_out": [
        ("Potushili!", "Fire's out!"),
        ("Ogon' sbit!", "The fire's beaten down!"),
        ("Pogaslo! Zhivyom!", "It's out! We live!"),
    ],
    "v_hatch_hull": [
        ("Moy lyuk zaklinilo!", "My hatch is jammed!"),
        ("Lyuk ne otkryvaetsya! Zaelo!", "The hatch won't open! It's stuck!"),
        ("Lyuk mekhanika zaklinilo!", "The driver's hatch is jammed!"),
    ],
    "v_hatch_turret": [
        ("Bashennyy lyuk ne poddayotsya!", "The turret hatch won't shift!"),
        ("Verkhniy lyuk zaklinilo!", "The top hatch is jammed!"),
        ("Lyuk v bashne zaelo! Cherez nizhniy!", "The turret hatch is stuck! Out through the floor!"),
    ],
    "v_fuel_gone": [
        ("Vsyo, toplivu konets - vytekla vsya.", "That's the last of the fuel - it's all run out of her."),
        ("Baki sukhie. Priekhali.", "The tanks are dry. Journey's end."),
        ("Solyarka konchilas'. Stoim.", "The diesel's finished. We're stopped."),
    ],
    "v_seized": [
        ("Zaklinilo namertvo. Dvigatelyu kryshka.", "She's seized solid. That's the engine."),
        ("Motor skhvatilo. Vsyo, otezdilis'.", "The motor's seized. That's it, we've done our driving."),
        ("Dizel' zaklinil. Ne provernut'.", "The diesel's seized. It won't turn over."),
    ],
    "v_boiling": [
        ("Kipit - dvigatel' teryaet silu!", "She's boiling - the engine's losing power!"),
        ("Peregrev! Motor ne tyanet!", "Overheating! The motor's not pulling!"),
        ("Zakipela! Par iz-pod broni!", "She's boiled! Steam from under the armour!"),
    ],
    "tank_bail": [
        ("Ekipazh, iz mashiny!", "Crew, out of the tank!"),
        ("Vsyo, otvoevalas'! Vylezay!", "She's done fighting! Climb out!"),
        ("Pokidaem! Cherez nizhniy lyuk!", "Abandon her! Through the floor hatch!"),
        ("Mashina podbita! Vsem naruzhu!", "The tank's knocked out! Everybody out!"),
    ],
    "tank_fire": [
        ("Gorim! Ekipazh, iz mashiny!", "We're burning! Crew, out of the tank!"),
        ("Pozhar! Prygay, poka ne rvanulo!", "Fire! Jump before she blows!"),
        ("Goryu! Lyuki! Otkryvay lyuki!", "I'm burning! Hatches! Open the hatches!"),
        ("Ogon' v boevom! Vse von!", "Fire in the fighting compartment! All out!"),
    ],
    # ------------------------------------------------------------------ a landing from the sea
    "land_coxswain": [
        ("Doloy s katera! Idu za vtoroy volnoy.", "Off my boat! I'm going back for the next wave."),
        ("Vse na bereg! Mne nazad nado!", "Everybody ashore! I've got to go back!"),
        ("Prygay! Dal'she ne podoydu!", "Jump! I can't go in any closer!"),
        ("Desant, za bort! Zhivo, zhivo!", "Landing party, over the side! Quick, quick!"),
    ],
    "land_beachmaster": [
        ("Von s berega! K prokhodu - begom!", "Off the beach! Up to the exit - at the double!"),
        ("Ne lezhat' na peske! Vperyod!", "Don't lie on the sand! Forward!"),
        ("Ne tolpit'sya u vody! Ukhodi s plyazha!", "Don't crowd the waterline! Get off the beach!"),
        ("Osvobodit' bereg! Sleduyushchie idut!", "Clear the shore! The next lot are coming in!"),
    ],
    "land_no_fire": [
        ("Otkaz. Eto po svoim. Ogon' ne otkroyu.", "Negative. That is on our own men. Will not fire."),
        ("Ne mogu. Tam nashi. Ognya ne dam.", "Cannot comply. Our men are there. No fire."),
        ("Tsel' v raspolozhenii svoikh. Otkaz.", "Target is inside our own troops. Refused."),
        ("Slishkom blizko k desantu. Strelyat' ne budu.", "Too close to the landing force. I will not fire."),
    ],
    "land_lookout": [
        ("{n} katerov stroem, idut na {where}!", "{n} boats in line, coming in on {where}!"),
        ("Desant! {n} katerov, kurs na {where}!", "Landing! {n} boats, heading for {where}!"),
        ("Vizhu {n} barzh! Podkhodyat k {where}!", "I see {n} barges! Closing on {where}!"),
        ("S morya idut! {n} sudov, uchastok {where}!", "Coming in from the sea! {n} craft, sector {where}!"),
    ],
    # ------------------------------------------------------------------ comrades
    "c_warn": [
        ("Oglyanis'! {dir}!", "Look round! {dir}!"),
        ("Smotri {dir}! Frits ryadom!", "Look {dir}! Fritz is close!"),
        ("{dir}! Odin k tebe polzyot!", "{dir}! One of them crawling at you!"),
    ],
    "c_warn_sniper": [
        ("Zamri! Snayper {dir}!", "Freeze! Sniper {dir}!"),
        ("Snayper {dir}! Kasku ne pokazyvay!", "Sniper {dir}! Don't show your helmet!"),
        ("{dir} snayper sidit! Polzkom!", "There's a sniper {dir}! Crawl!"),
    ],
    "c_warn_mg": [
        ("Pulemyot {dir}! Tam ne proydyosh'!", "Machine gun {dir}! You won't get across there!"),
        ("Stoy! Pulemyot {dir} prostrelivaet!", "Stop! The gun {dir} covers that!"),
        ("Prignis'! Pulemyot {dir}!", "Duck! Machine gun {dir}!"),
    ],
    "c_warn_tank": [
        ("Tank {dir}! On tebya vidit!", "Tank {dir}! He's seen you!"),
        ("Ukhodi! Tank {dir}!", "Get away! Tank {dir}!"),
        ("Tank {dir}! V shchel', bystro!", "Tank {dir}! Into the slit, quick!"),
    ],
    "c_go": [
        ("{Poshyol|Poshla}! Derzhu ikh!", "Go! I've got them!"),
        ("Seychas! Begi, ya strelyayu!", "Now! Run, I'm firing!"),
        ("Ryvkom! Ya b'yu po nim!", "One rush! I'm firing on them!"),
    ],
    "c_arc": [
        ("Zaryazhay spokoyno. Ya glyazhu.", "Load in peace. I'm watching."),
        ("Tvoy sektor moy! Vozis'!", "Your sector's mine! Get on with it!"),
        ("Menyay disk! Ya za tebya smotryu!", "Change the drum! I'm watching for you!"),
    ],
    "c_mag": [
        ("Lovi oboymu!", "Catch - a clip!"),
        ("Na, patrony! Kidayu!", "Here, rounds! Throwing them!"),
        ("Rozhok derzhi! Posledniy ne trat'!", "Take a magazine! Don't waste your last!"),
    ],
    "c_drag": [
        ("Tashchu tebya! Poterpi!", "I'm dragging you! Bear with it!"),
        ("Obkhvati za sheyu! Polzyom!", "Arm round my neck! We crawl!"),
        ("Ne broshu! V voronku tebya!", "I won't leave you! Into the crater with you!"),
    ],
    "c_stay": [
        ("Ya tut posizhu. S toboy.", "I'll sit here. With you."),
        ("Ne {odin|odna} ty. Ya ryadom.", "You're not alone. I'm beside you."),
        ("Lezhi. Ya nikuda ne denus'.", "Lie still. I'm not going anywhere."),
    ],
    "c_smoke": [
        ("Dym <postavil|postavila>! Ukhodi!", "Smoke's down! Get out!"),
        ("Pod dymom nazad! Zhivo!", "Back under the smoke! Quick!"),
        ("<Zadymil|Zadymila>! Otpolzay!", "I've smoked it! Crawl back!"),
    ],
    "c_pair": [
        ("Ya za toboy!", "I'm behind you!"),
        ("Plecho v plecho! Poshli!", "Shoulder to shoulder! Go!"),
        ("Ne {odin|odna} idyosh'. Ya tut.", "You're not going alone. I'm here."),
    ],
    "c_gun": [
        ("Pervyy nomer ubit! Beru pulemyot!", "Number one's killed! I'm taking the gun!"),
        ("Pulemyot tsel! Ya lozhus' za nego!", "The gun's whole! I'm getting behind it!"),
        ("Ya za Maksim! Podavay lentu!", "I'm on the Maxim! Feed the belt!"),
    ],
    "c_rally": [
        ("{On poshyol|Ona poshla} - i my poydyom!", "{He|She}'s gone - so will we!"),
        ("Vstavay, bratsy! Ne brosim {ego|eyo}!", "Up, brothers! We won't leave {him|her} to it!"),
        ("Za {nim|ney}, rebyata! Chego lezhim?", "After {him|her}, lads! What are we lying here for?"),
    ],
    "c_grudge": [
        ("Na uzh. Podavis'.", "Here, then. Choke on it."),
        ("Beri. Spasibo ne nado.", "Take it. Spare me the thanks."),
        ("Derzhi. Ty by mne ne dal.", "Here. You wouldn't have given me any."),
    ],
    "c_shirk": [
        ("U {nego|neyo} svoyo est'. Oboydyotsya.", "{He|She}'s got {his|her} own. {He|She}'ll manage."),
        ("{Emu|Ey}? Ne dam.", "{Him|Her}? {He|She} gets nothing from me."),
        ("{Sam vinovat, sam|Sama vinovata, sama} pust' i polzyot.", "{His|Her} own fault. Let {him|her} crawl for it {himself|herself}."),
    ],
    "c_food": [
        ("Derzhi sukhar'. Pogryzi.", "Take a rusk. Gnaw on it."),
        ("Kashi <ostavil|ostavila> tebe. Esh'.", "I saved you some kasha. Eat."),
        ("Na, khleba otlomi.", "Here, break off some bread."),
    ],
    "c_water": [
        ("Na flyagu. Popey.", "Here's my flask. Have a drink."),
        ("Voda est'. Glotni, ne stesnyaysya.", "There's water. Take a swallow, don't be shy."),
        ("Pey, tol'ko vsyu ne vypey.", "Drink, only don't finish it."),
    ],
    "c_wound": [
        ("Pokazhi ranu. Perevyazhu zanovo.", "Show me the wound. I'll dress it again."),
        ("Bint promok. Day smenyu.", "The bandage is soaked. Let me change it."),
        ("Sidi smirno. Povyazku popravlyu.", "Sit still. I'll put the dressing right."),
    ],
    "c_dig": [
        ("Otdokhni. Ya dokopayu.", "Rest. I'll finish the digging."),
        ("Davay smenyu. Ruki-to v krov'.", "Let me spell you. Your hands are raw."),
        ("Vdvoyom bystree. Day syuda.", "Two's quicker. Give it here."),
    ],
    "c_stag": [
        ("Podremli. Ya posmotryu.", "Have a doze. I'll keep an eye out."),
        ("Lozhis'. Moya ochered' ne spat'.", "Lie down. It's my turn to stay awake."),
        ("Spi, poka tikho. Ya na chasakh.", "Sleep while it's quiet. I'm on watch."),
    ],
    "c_wake": [
        ("Prosypaysya. Tebe zastupat'.", "Wake up. You're on."),
        ("Ey, pod'yom. Menya smeni.", "Hey, up. Relieve me."),
        ("Vstavay, sonya. Na post pora.", "Up, sleepyhead. Time for your post."),
    ],
    "c_tip": [
        ("Patrony schitay. Vsegda.", "Count your rounds. Always."),
        ("Po trope ne khodi - miny.", "Keep off the path - mines."),
        ("Dvazhdy s odnogo mesta ne strelyay.", "Never fire twice from the same spot."),
    ],
    "c_story": [
        ("Videl by ty {ego|eyo} vchera. {Odin|Odna} na troikh.", "You should have seen {him|her} yesterday. One against three."),
        ("Pro {nego|neyo} vsya rota govorit.", "The whole company's talking about {him|her}."),
        ("Granatoy dzot {zatknul. Sam, odin|zatknula. Sama, odna}.", "Shut up a bunker with a grenade. All by {himself|herself}."),
    ],
    "c_story_nick": [
        ("Slykhal? {On|Ona} teper' {nick}.", "Heard? {He|She}'s {nick} now."),
        ("{nick} - vsya rota tak zovyot.", "{nick} - the whole company calls {him|her} that."),
        ("Prozvali {ego|eyo} {nick}. Prikleilos'.", "They've named {him|her} {nick}. It stuck."),
    ],
    "c_shame": [
        ("{Strusil on|Strusila ona}. Vse videli.", "{He|She} funked it. Everyone saw."),
        ("V boyu {ego|eyo} ne bylo. Potom {nashyolsya|nashlas'}.", "{He|She} wasn't there in the fight. Turned up afterwards."),
        ("Ranenogo {brosil i upolz|brosila i upolzla}. Zapomnyu.", "Left a wounded man and crawled off. I'll remember."),
    ],
    "c_word": [
        ("Ya rotnomu pro tebya <skazal|skazala>.", "I told the company commander about you."),
        ("<Zastupilsya|Zastupilas'> za tebya. Vyslushali.", "I spoke up for you. They listened."),
        ("Starshina teper' znaet, kto eto sdelal.", "The starshina knows now who did it."),
    ],
    "c_suit": [
        ("Nu, smotri sam.", "Well, see for yourself."),
        ("Ne khochesh' - ne nado.", "If you don't want it, don't."),
        ("Volya tvoya. Lezhit tut, esli chto.", "Your choice. It's lying here if need be."),
    ],
    "c_owe": [
        ("Vek ne zabudu.", "I'll not forget it as long as I live."),
        ("Ya <tvoy dolzhnik|tvoya dolzhnitsa>, {bratok|sestrichka}.", "I'm in your debt, {brother|sister}."),
        ("{Vyruchil|Vyruchila} ty menya. Sochtyomsya.", "You got me out of it. We'll square it."),
    ],
    "c_report": [
        ("Dokladyvayu po otdeleniyu.", "Reporting on the section."),
        ("Razreshite doklad: lyudi, patrony.", "Permission to report: men and rounds."),
        ("Dolozhu, kak dela u nas.", "I'll report how we stand."),
    ],
    "c_request": [
        ("Razreshite vopros.", "Permission to ask a question."),
        ("Delo est'. Na minutu.", "There's a matter. One minute."),
        ("Pozvol'te skazat', esli ne zanyaty.", "Allow me a word, if you're not busy."),
    ],
    "c_wont": [
        ("{name} {sel|sela} i sidit. Ne podnyat'.", "{name}'s sat down and stays down. Can't get {him|her} up."),
        ("{name} dal'she ne poydyot. {Slomalsya|Slomalas'}.", "{name} won't go any further. {He|She}'s broken."),
        ("{name} otkazyvaetsya. Govorit - khvatit.", "{name} refuses. Says {he|she}'s had enough."),
    ],
    "c_newman": [
        ("{Noven'kiy sam ne svoy|Noven'kaya sama ne svoya}. Glyadite za {nim|ney}.", "The new {man|girl}'s not {himself|herself}. Keep an eye on {him|her}."),
        ("{Molodoy ves' belyy|Molodaya vsya belaya} sidit. Molchit.", "The youngster's sitting there white. Not a word."),
        ("Popolnenie plachet v okope. Tikho.", "The replacement's crying in {his|her} hole. Quietly."),
    ],
    "c_sentries": [
        ("Okhranenie <vystavil|vystavila>. Smena cherez dva chasa.", "Outposts are set. Relief in two hours."),
        ("Chasovye na mestakh. Parol' znayut.", "Sentries in place. They know the password."),
        ("Posty <proveril|proverila>. Ne spyat.", "I've checked the posts. Nobody's asleep."),
    ],
    "c_done_it": [
        ("Sdelano. Zhdat' bylo nekogo.", "It's done. There was nobody to wait for."),
        ("Ya sam upravilsya. Ne serchayte.", "I saw to it myself. No offence meant."),
        ("Delo stoyalo. Ya <vzyalsya|vzyalas'>.", "The job was standing idle. I took it on."),
    ],
    "c_runner": [
        ("Svyaznoy zdes'. Komu nesti?", "Runner here. Who's it for?"),
        ("Gotov bezhat'. Davayte paket.", "Ready to run. Give me the packet."),
        ("Svyaznoy ot rotnogo. Zhdu prikaza.", "Runner from the company commander. Awaiting orders."),
    ],
    "c_orderly": [
        ("Kotelok <prinyos|prinesla>. Kasha goryachaya.", "I've brought your mess tin. The kasha's hot."),
        ("Kipyatok est'. Sogreytes'.", "There's boiling water. Warm yourself."),
        ("Poesh'te. Kogda eshchyo pridyotsya.", "Eat. Who knows when you'll next get the chance."),
    ],
    "c_signals": [
        ("Vas k apparatu.", "You're wanted on the telephone."),
        ("Polk vyzyvaet.", "Regiment's calling."),
        ("Shifrovka prishla. Vam lichno.", "A cipher's come in. For you personally."),
    ],
    "c_stripes_proud": [
        ("S lychkami tebya! Obmyt' by.", "Congratulations on the stripes! We ought to wet them."),
        ("Nash serzhant! Pravil'no dali.", "Our own sergeant! They did right."),
        ("{Zasluzhil|Zasluzhila}. Nosi na zdorov'e.", "You earned them. Wear them in good health."),
    ],
    "c_stripes_cool": [
        ("Nu, serzhant. Poglyadim.", "Well, Sergeant. We'll see."),
        ("Vchera ryadom {lezhal|lezhala}, segodnya komanduesh'.", "Yesterday you lay beside me, today you give orders."),
        ("Lychki - ne golova. Ne zaznavaysya.", "Stripes aren't brains. Don't get above yourself."),
    ],
    "c_commission": [
        ("Tovarishch leytenant, znachit. Nu dela.", "Comrade Lieutenant, is it. Well, well."),
        ("Pogony ofitserskie. A ya tebya ryadovym pomnyu.", "Officer's boards. And I remember you a private."),
        ("Teper' na 'vy'? Ladno, privyknu.", "So it's the formal 'you' now? All right, I'll get used to it."),
    ],
    "c_checks": [
        ("Lyudi tvoi kak? Derzhatsya?", "Your men - how are they? Holding up?"),
        ("Chto v otdelenii? Bez prikras.", "What's the state of the section? No varnish."),
        ("Bol'nye, ranenye est' u tebya?", "Any sick or wounded with you?"),
    ],
    "c_advise": [
        ("Razreshite, tovarishch leytenant.", "If I may, Comrade Lieutenant."),
        ("Tovarishch leytenant, est' mysl'. Vyslushaete?", "Comrade Lieutenant, a suggestion. Will you hear it?"),
        ("Pozvol'te slovo, tovarishch komandir.", "With respect, Comrade Commander - a word."),
        ("Razreshite soobrazhenie dolozhit'.", "Permission to put a consideration to you."),
        ("Ya chelovek staryy, tovarishch leytenant. Poslushayte.", "I'm an old hand, Comrade Lieutenant. Hear me."),
    ],
    # ------------------------------------------------------------------ needs
    "n_ask_food": [
        ("Zemlyak, sukharya ne naydyotsya?", "Countryman, you wouldn't have a rusk?"),
        ("Est' chto pozhevat'? Vtoroy den' pusto.", "Anything to chew on? Second day with nothing."),
        ("Podelis' khlebom, bratok.", "Share your bread, brother."),
        ("Korochku by. Otdam s payka.", "Just a crust. I'll pay you back from my ration."),
        ("U tebya ne ostalos' chego? Zhivot svodit.", "Nothing left over, have you? My belly's cramping."),
    ],
    "n_ask_water": [
        ("Day glotnut'. Vo rtu peresokhlo.", "Give me a swallow. My mouth's dried up."),
        ("Voditsy ne ostalos'?", "Any water left?"),
        ("Flyaga pustaya. Vyruchi, bratok.", "My flask's empty. Help me out, brother."),
        ("Odin glotok. Bol'she ne proshu.", "One swallow. I ask no more."),
        ("Pit' khochu - sil net. Est' u tebya?", "I'm that thirsty I can't stand it. Have you any?"),
    ],
    "n_share": [
        ("Na moyo. Tebe nuzhnee.", "Take mine. You need it more."),
        ("Esh'. Ya <syt|syta>.", "Eat. I've had enough."),
        ("Beri moyu payku. Bez razgovorov.", "Take my ration. No arguments."),
        ("Derzhi. Komandir poterpit.", "Here. Your commander can go without."),
        ("Mne segodnya ne lezet. Doeday.", "I've no stomach for it today. Finish it."),
    ],
    "n_sleep": [
        ("Lozhis'. Ty na nogakh ne stoish'.", "Lie down. You can't stand on your feet."),
        ("Spat'. Eto prikaz.", "Sleep. That's an order."),
        ("Privalis' i spi. Razbuzhu.", "Lean back and sleep. I'll wake you."),
        ("Dva chasa tvoi. Zakryvay glaza.", "You've two hours. Shut your eyes."),
        ("Ot sonnogo tolku net. Lozhis'.", "A sleepy man's no use. Get down."),
    ],
}}
