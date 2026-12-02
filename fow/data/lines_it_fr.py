"""More for the Italians and the French to say: the fante of the Regio Esercito with his gavetta and his
gallette, the poilu of 1940 and the Free Frenchman after him with his singe and his pinard.

Each entry is (the line as he says it, the English a wartime film would put under it).  Keys and their
variants are the speech director's (a base key, then .vet, .green, .mg and so on for who is speaking and
what is happening to him); the th_ keys are five lines in order, one man's small story over a day.
"""
from __future__ import annotations

LINES: dict[str, dict[str, list[object]]] = {
    # ====================================================================================== Italian
    "it": {
        # ------------------------------------------------------------ calls
        "s_contact": [
            ("Eccoli!", "There they are!"),
            ("Il nemico! Là davanti!", "The enemy! Out front!"),
            ("Movimento davanti!", "Movement to the front!"),
            ("All'erta! Arrivano!", "Stand to! They're coming!"),
            ("Vengono avanti!", "They're coming on!"),
            ("Li vedo! Sono là!", "I see them! Over there!"),
        ],
        "s_contact.dir": [
            ("Nemico {dir}!", "Enemy {dir}!"),
            ("Eccoli, {dir}!", "There they are, {dir}!"),
            ("Movimento {dir}!", "Movement {dir}!"),
            ("Fanteria {dir}!", "Infantry {dir}!"),
        ],
        "s_contact.second": [
            ("Li vedo anch'io!", "I see them too!"),
            ("Quanti sono?", "How many of them?"),
            ("Sono almeno una squadra!", "A section of them at least!"),
            ("Dove? Non vedo niente!", "Where? I can't see a thing!"),
            ("Vengono a sbalzi!", "They're coming in bounds!"),
        ],
        "s_contact.night": [
            ("Chi va là?!", "Who goes there?!"),
            ("Ombre! Si muove qualcosa!", "Shadows! Something's moving!"),
            ("Ho sentito un rumore!", "I heard something!"),
        ],
        "s_contact.whisper": [
            ("Sst... qualcuno davanti.", "Ssh... somebody out front."),
            ("Fermi. Non siamo soli.", "Hold still. We're not alone."),
            ("Zitti... li sento.", "Quiet... I can hear them."),
        ],
        "s_contact.vs_uk": [
            ("I Tommy!", "The Tommies!"),
            ("Arrivano gli inglesi!", "The English are coming!"),
            ("Tommy davanti!", "Tommies out front!"),
        ],
        "s_contact.vs_usa": [
            ("Gli americani!", "The Americans!"),
            ("Arrivano gli americani!", "The Americans are coming!"),
        ],
        "s_contact.vs_ussr": [
            ("I russi!", "The Russians!"),
            ("Arrivano i russi!", "The Russians are coming!"),
            ("Ivan viene avanti!", "Ivan's coming on!"),
        ],
        "s_contact.vs_france": [
            ("I francesi!", "The French!"),
            ("Francesi davanti!", "French out front!"),
        ],
        "s_mg": [
            ("Mitragliatrice! Giù la testa!", "Machine gun! Heads down!"),
            ("Una mitraglia! A terra!", "A machine gun! Get down!"),
            ("Hanno una mitragliatrice!", "They've got a machine gun!"),
        ],
        "s_mg.dir": [
            ("Mitragliatrice {dir}!", "Machine gun {dir}!"),
            ("La mitraglia è {dir}!", "The gun's {dir}!"),
        ],
        "s_sniper": [
            ("Tiratore scelto!", "Sharpshooter!"),
            ("C'è un cecchino! Giù!", "There's a sniper! Down!"),
            ("Un cecchino! State bassi!", "A sniper! Keep low!"),
        ],
        "s_tank": [
            ("Carri! Carri nemici!", "Tanks! Enemy tanks!"),
            ("Arrivano i carri!", "Tanks coming!"),
            ("Un carro! Il pezzo anticarro!", "A tank! Get the anti-tank gun!"),
        ],
        "s_tank.named": [
            ("{tank}! {dir}!", "{tank}! {dir}!"),
            ("Un {tank}! Arriva un {tank}!", "A {tank}! A {tank} coming!"),
        ],
        "s_grenade": [
            ("Bomba! Giù!", "Grenade! Down!"),
            ("Attenti alla bomba!", "Watch the grenade!"),
            ("Lancio la bomba!", "Throwing a grenade!"),
        ],
        "s_reload": [
            ("Cambio caricatore!", "Changing magazine!"),
            ("Sto ricaricando!", "I'm reloading!"),
            ("Un momento - ricarico!", "A moment - reloading!"),
        ],
        "s_medic": [
            ("Un portaferiti, presto!", "A stretcher-bearer, quick!"),
            ("Barellieri! Qui!", "Stretcher-bearers! Here!"),
            ("C'è un ferito! Aiuto!", "Man wounded here! Help!"),
        ],
        "s_medic.again": [
            ("Portaferiti! Per l'amor di Dio!", "Stretcher-bearer! For the love of God!"),
            ("Non viene nessuno?! Aiuto!", "Is nobody coming?! Help!"),
        ],
        "s_retreat": [
            ("Via! Via di qui!", "Out! Out of here!"),
            ("Ripiegare!", "Fall back!"),
            ("Si torna indietro!", "We're going back!"),
        ],
        "s_attack": [
            ("Fuori! Avanti!", "Up and out! Forward!"),
            ("Sotto, ragazzi!", "At them, lads!"),
            ("Andiamo! Muoversi!", "Let's go! Move!"),
        ],
        "s_attack.charge": [
            ("Avanti Savoia!", "Forward, Savoy!"),
            ("Savoia! Savoia!", "Savoy! Savoy!"),
            ("Alla baionetta!", "With the bayonet!"),
        ],
        "s_surrender": [
            ("Mi arrendo! Non sparate!", "I surrender! Don't shoot!"),
            ("Basta! Ci arrendiamo!", "Enough! We give up!"),
        ],
        # ------------------------------------------------------------ the noise of a fight
        "under_fire": [
            ("Ci sparano addosso!", "They're shooting at us!"),
            ("Ma dove sono?!", "But where are they?!"),
            ("State giù, per Dio!", "Stay down, by God!"),
            ("Chi li vede? Chi li vede?!", "Who can see them? Who can see them?!"),
            ("Porca miseria, da dove viene?!", "Damn it all, where's it coming from?!"),
            ("Testa bassa! Testa bassa!", "Head down! Head down!"),
        ],
        "under_fire.mg": [
            ("Quella mitraglia ci inchioda!", "That machine gun's nailing us down!"),
            ("È la Bren! Giù!", "It's the Bren! Down!"),
        ],
        "under_fire.mortar": [
            ("Mortai! Ci hanno inquadrati!", "Mortars! They've got our range!"),
            ("Le bombe da mortaio! Nelle buche!", "Mortar bombs! Into the holes!"),
        ],
        "under_fire.arty": [
            ("L'artiglieria! Tutti nelle buche!", "Artillery! Everybody in the holes!"),
            ("I venticinque libbre! Giù!", "The twenty-five pounders! Down!"),
        ],
        "under_fire.sniper": [
            ("Un colpo solo... è un cecchino.", "Single shots... it's a sniper."),
            ("Non alzarti - ci tiene d'occhio!", "Don't get up - he's watching us!"),
        ],
        "under_fire.tank": [
            ("Il carro ci spara addosso!", "The tank's firing on us!"),
            ("Via dal carro! Ci ha visti!", "Away from the tank! It's seen us!"),
        ],
        "under_fire.vet": [
            ("Tirano alto. State giù e basta.", "They're shooting high. Just stay down."),
            ("Calma. Aspettate la vampa.", "Easy. Wait for the flash."),
        ],
        "under_fire.green": [
            ("Sparano a noi? Sparano a noi!", "Are they shooting at us? They are!"),
            ("Sergente! Che devo fare?!", "Sergeant! What do I do?!"),
        ],
        "under_fire.joker": [
            ("Ce l'hanno proprio con me!", "It's me they've got it in for!"),
            ("E la mamma mi voleva prete!", "And mother wanted me to be a priest!"),
        ],
        "under_fire.pious": [
            ("Madonna santa, tienimi la mano.", "Holy Mother, hold my hand."),
            ("Sant'Antonio, pensaci tu!", "Saint Anthony, see to it!"),
        ],
        "under_fire.grim": [
            ("Lo sapevo. Lo sapevo io.", "I knew it. I knew it."),
            ("E i nostri cannoni? Dormono!", "And our guns? Asleep!"),
        ],
        "near_miss": [
            ("Per un pelo!", "By a hair!"),
            ("Madonna, che vicina!", "Mother of God, that was close!"),
            ("L'ho sentita fischiare!", "I heard that one whistle!"),
            ("Questa era la mia!", "That one had my name on it!"),
        ],
        "pinned": [
            ("Non posso muovermi!", "I can't move!"),
            ("Siamo inchiodati!", "We're pinned down!"),
            ("Non alzo neanche la testa!", "I can't even lift my head!"),
        ],
        "moving": [
            ("Vado io!", "I'm going!"),
            ("Faccio lo sbalzo!", "Making my bound!"),
            ("Passo avanti - coprite!", "Going forward - cover me!"),
        ],
        "covering": [
            ("Vai! Sparo io!", "Go! I'm firing!"),
            ("Copro! Corri!", "Covering! Run!"),
            ("Ci penso io - vai!", "I've got it - go!"),
        ],
        "out_of_ammo": [
            ("Non ho più un colpo!", "I haven't a round left!"),
            ("Finite! Sono a secco!", "All gone! I'm dry!"),
            ("Qualcuno ha cartucce?!", "Anybody got cartridges?!"),
        ],
        "last_mag": [
            ("L'ultimo caricatore!", "Last clip!"),
            ("Mi resta un caricatore solo!", "I've one clip left!"),
        ],
        "jam": [
            ("Inceppato!", "Jammed!"),
            ("Si è inceppato, porca miseria!", "It's jammed, damn it!"),
            ("Il Breda s'è piantato di nuovo!", "The Breda's stuck again!"),
        ],
        "got_him": [
            ("L'ho preso!", "I got him!"),
            ("È giù!", "He's down!"),
            ("Centrato!", "Hit him square!"),
            ("Quello non si alza più!", "That one's not getting up!"),
            ("Beccato!", "Bagged him!"),
            ("Uno è caduto!", "One's gone down!"),
        ],
        "got_him.vet": [
            ("Fatto.", "Done."),
            ("Uno. Avanti il prossimo.", "One. Next."),
        ],
        "got_him.green": [
            ("L'ho colpito... l'ho colpito io!", "I hit him... I hit him!"),
            ("È caduto... Dio mio, è caduto.", "He fell... my God, he fell."),
        ],
        "got_him.joker": [
            ("Saluti a casa!", "My regards to the family!"),
            ("Quello non paga più le tasse!", "That one's done paying taxes!"),
        ],
        "good_shot": [
            ("Bel colpo!", "Good shot!"),
            ("Bravo, l'hai preso!", "Well done, you got him!"),
            ("Che mira, ragazzo!", "What an eye, lad!"),
        ],
        "missed": [
            ("Mancato!", "Missed!"),
            ("Accidenti, alto!", "Blast it, high!"),
        ],
        "shelling": [
            ("Arriva! A terra!", "Incoming! Get down!"),
            ("Nelle buche! Nelle buche!", "Into the holes! Into the holes!"),
            ("Ci tirano addosso coi cannoni!", "They're on us with the guns!"),
            ("Giù! Questa è vicina!", "Down! This one's close!"),
            ("State bassi finché dura!", "Keep low while it lasts!"),
        ],
        "shelling.vet": [
            ("Questa passa. Quella dopo no.", "This one's going over. Not the next."),
            ("È roba grossa. Bocca aperta.", "That's the heavy stuff. Mouth open."),
        ],
        "shelling.green": [
            ("Quando finisce? Quando finisce?!", "When does it stop? When does it stop?!"),
            ("Ci ammazzano tutti qua dentro!", "They'll kill us all in here!"),
        ],
        "panic": [
            ("Basta! Basta! Non ne posso più!", "Enough! Enough! I can't take any more!"),
            ("Via! Scappiamo!", "Out! Let's run!"),
            ("Siamo perduti!", "We're done for!"),
            ("Mamma mia, mamma mia...", "Oh mother, oh mother..."),
        ],
        "steady": [
            ("Guardami. Stai con me.", "Look at me. Stay with me."),
            ("Coraggio. Passa anche questa.", "Courage. This will pass too."),
            ("Fermo lì. Respira piano.", "Hold still. Breathe slowly."),
            ("Non sei solo, capito?", "You're not alone, understand?"),
        ],
        "steady.nco": [
            ("Tu resti qui con me, soldato.", "You're staying here with me, soldier."),
            ("Nessuno scappa. Guarda il fucile.", "Nobody runs. Mind your rifle."),
        ],
        "nco_fire": [
            ("Su la testa e sparate!", "Heads up and shoot!"),
            ("Rispondete al fuoco!", "Return their fire!"),
            ("Sparate, per Dio, sparate!", "Shoot, by God, shoot!"),
        ],
        "nco_spread": [
            ("Distanziatevi!", "Space yourselves out!"),
            ("Non ammucchiatevi, bestie!", "Don't bunch up, you oxen!"),
        ],
        "nco_up": [
            ("In piedi! Avanti!", "On your feet! Forward!"),
            ("Alzatevi! Non si resta qui!", "Get up! We don't stay here!"),
            ("Forza, su! Uno sbalzo ancora!", "Come on, up! One more bound!"),
        ],
        "buddy_down": [
            ("{name} è a terra!", "{name} is down!"),
            ("Hanno colpito {name}!", "They've hit {name}!"),
            ("{name}! Rispondi, {name}!", "{name}! Answer me, {name}!"),
        ],
        "buddy_dead": [
            ("{name} non si muove più...", "{name} isn't moving..."),
            ("È {andato|andata}. {name} è {andato|andata}.", "{He|She}'s gone. {name} is gone."),
            ("No, {name}, no...", "No, {name}, no..."),
        ],
        "comfort": [
            ("È una ferita da niente, vedrai.", "It's nothing much, you'll see."),
            ("Stai fermo. Ti porto via io.", "Lie still. I'll get you out."),
            ("Coraggio, vai a casa adesso.", "Courage, you're going home now."),
            ("Stringi la mia mano.", "Squeeze my hand."),
        ],
        "medic_coming": [
            ("Vengo! Non muoverti!", "Coming! Don't move!"),
            ("Eccomi, sono qui!", "Here I am, I'm here!"),
            ("{Tienilo fermo|Tienila ferma}, arrivo!", "Hold {him|her} still, I'm coming!"),
        ],
        "hit_light": [
            ("Mi hanno beccato!", "They've winged me!"),
            ("Accidenti! Al braccio!", "Blast! In the arm!"),
            ("Solo un graffio!", "Only a scratch!"),
            ("Brucia, porca miseria!", "It burns, damn it!"),
        ],
        "hit_bad": [
            ("Mi hanno preso... è brutta!", "They got me... it's bad!"),
            ("Madonna! Aiutatemi!", "Holy Mother! Help me!"),
            ("Sono <ferito|ferita>! Non lasciatemi!", "I'm hit! Don't leave me!"),
            ("Mamma! Mamma!", "Mother! Mother!"),
            ("Portatemi via di qui!", "Get me out of here!"),
        ],
        "bleeding": [
            ("Non si ferma... il sangue...", "It won't stop... the blood..."),
            ("Perdo troppo sangue!", "I'm losing too much blood!"),
        ],
        "dying": [
            ("Dite a mia moglie...", "Tell my wife..."),
            ("Un po' d'acqua... per carità...", "A little water... for pity's sake..."),
            ("Voglio vedere casa mia...", "I want to see my home..."),
            ("Gesù... Gesù mio...", "Jesus... my Jesus..."),
        ],
        "moan_weak": [
            ("Sono <stanco... tanto stanco|stanca... tanto stanca>...", "I'm tired... so tired..."),
            ("Non sento più le gambe...", "I can't feel my legs..."),
            ("C'è qualcuno...?", "Is anybody there...?"),
        ],
        "pray_fear": [
            ("Santa Maria, madre di Dio...", "Holy Mary, mother of God..."),
            ("Padre nostro, che sei nei cieli...", "Our Father, who art in heaven..."),
        ],
        "curse": [
            ("Porco mondo!", "Damn this world!"),
            ("Accidenti a loro!", "Curse the lot of them!"),
            ("Mannaggia la miseria!", "Damn and blast it!"),
            ("Figli di un cane!", "Sons of dogs!"),
        ],
        "pow_taken": [
            ("Mani in alto!", "Hands up!"),
            ("Fuori! Con le mani alzate!", "Come out! Hands raised!"),
            ("Fermo! Butta il fucile!", "Stand still! Drop the rifle!"),
        ],
        "going_well": [
            ("Scappano! Li abbiamo!", "They're running! We've got them!"),
            ("Cedono! Sotto, sotto!", "They're giving way! At them!"),
            ("Stavolta va bene, ragazzi!", "It's going right this time, lads!"),
        ],
        "going_badly": [
            ("Sono troppi!", "There are too many of them!"),
            ("Ci stanno aggirando!", "They're getting round us!"),
            ("Qui non teniamo più!", "We can't hold here!"),
        ],
        "after_fight": [
            ("Feriti? Rispondete!", "Anyone hit? Answer up!"),
            ("Contatevi! Chi manca?", "Count off! Who's missing?"),
            ("Controllate le munizioni.", "Check your ammunition."),
        ],
        "after_fight.reply": [
            ("Presente.", "Present."),
            ("Tutto intero, sergente.", "All in one piece, sergeant."),
            ("Ancora vivo.", "Still alive."),
        ],
        "cheer": [
            ("È nostra! È nostra!", "It's ours! It's ours!"),
            ("Se ne vanno! Evviva!", "They're going! Hurrah!"),
            ("Ce l'abbiamo fatta!", "We've done it!"),
        ],
        "ack": [
            ("Signorsì!", "Yes, sir!"),
            ("Va bene, vado.", "All right, going."),
            ("Agli ordini!", "At your orders!"),
        ],
        "ack.keen": [
            ("Subito, sergente!", "At once, sergeant!"),
            ("Ci penso io!", "Leave it to me!"),
        ],
        "ack.grumble": [
            ("Signorsì... sempre noi.", "Yes, sir... always us."),
            ("Vado, vado. Che naia.", "I'm going, I'm going. What a life."),
            ("Facile dirlo da lì dietro.", "Easy to say from back there."),
        ],
        "ack.vet": [
            ("Va bene.", "All right."),
            ("Capito.", "Understood."),
        ],
        "ack.green": [
            ("Signorsì! Ehm... da che parte?", "Yes, sir! Er... which way?"),
            ("Io? Sì, sì, subito!", "Me? Yes, yes, at once!"),
        ],
        "ack.tired": [
            ("Sì... un momento.", "Yes... a moment."),
            ("Vado. Se le gambe reggono.", "Going. If my legs hold."),
        ],
        # ------------------------------------------------------------ a quiet hour
        "rain": [
            ("Piove. Ci mancava questa.", "Rain. That's all we needed."),
            ("Sono <bagnato|bagnata> fino alle ossa.", "I'm soaked to the bone."),
            ("Piove sempre sulla fanteria.", "It always rains on the infantry."),
        ],
        "snow": [
            ("Altra neve. Maledetta steppa.", "More snow. Cursed steppe."),
            ("Con queste scarpe, nella neve...", "In these boots, in the snow..."),
            ("Il vino è gelato nella borraccia.", "The wine's frozen in the canteen."),
        ],
        "heat": [
            ("Che caldo boia.", "What a murderous heat."),
            ("Mosche, sabbia e sete.", "Flies, sand and thirst."),
            ("L'acqua della borraccia scotta.", "The canteen water's scalding."),
        ],
        "fog": [
            ("Con questa nebbia non vedo niente.", "Can't see a thing in this fog."),
            ("Nebbia. Come a casa, in pianura.", "Fog. Like home, on the plain."),
        ],
        "mud": [
            ("Fango fin sopra le fasce.", "Mud over the puttees."),
            ("Questa terra è tutta sassi.", "This ground's nothing but stones."),
        ],
        "cold": [
            ("Che freddo cane.", "It's dog cold."),
            ("Non sento più le dita.", "I can't feel my fingers."),
            ("Un cappotto vero, mi darebbero?", "Would they give me a real greatcoat?"),
        ],
        "night": [
            ("Di notte ogni sasso si muove.", "At night every stone moves."),
            ("Non finisce mai, questa notte.", "It never ends, this night."),
            ("Senti? ...Niente. Il vento.", "Hear that? ...Nothing. The wind."),
        ],
        "dawn": [
            ("Fa giorno. Occhi aperti.", "Daylight coming. Eyes open."),
            ("Un'altra alba. Siamo ancora qui.", "Another dawn. We're still here."),
        ],
        "hungry": [
            ("Ho una fame da lupo.", "I'm hungry as a wolf."),
            ("Dal rancio di ieri, più niente.", "Nothing since yesterday's ration."),
            ("Mi mangerei anche le fasce.", "I could eat my puttees."),
        ],
        "tired": [
            ("Dormo in piedi.", "I'm asleep on my feet."),
            ("Tre notti che non chiudo occhio.", "Three nights without closing an eye."),
            ("Se mi siedo non mi alzo più.", "If I sit down I'll never get up."),
        ],
        "home": [
            ("A {town} adesso suonano le campane.", "The bells are ringing in {town} now."),
            ("Chissà la vigna, senza di me.", "I wonder about the vines, without me."),
            ("A {town} non ci crederanno mai.", "They'll never believe it in {town}."),
            ("Mia madre accende un cero ogni sera.", "My mother lights a candle every evening."),
        ],
        "the_dead": [
            ("Ieri eravamo in dodici.", "Yesterday there were twelve of us."),
            ("Il suo posto è ancora caldo.", "His place is still warm."),
            ("Chi glielo scrive, a sua madre?", "Who's going to write to his mother?"),
        ],
        "rumour": [
            ("Dicono che ci danno il cambio.", "They say we're being relieved."),
            ("Dicono che arrivano i carri nuovi.", "They say the new tanks are coming."),
            ("Il furiere dice: licenze a Natale.", "The quartermaster says leave at Christmas."),
            ("Pare che ci mandino in Russia.", "It seems they're sending us to Russia."),
            ("Dicono che a Roma cambia tutto.", "They say it's all changing in Rome."),
        ],
        "enemy": [
            ("Anche loro hanno una mamma.", "They've got mothers too."),
            ("Loro hanno tutto. Noi la fede.", "They have everything. We have faith."),
        ],
        "enemy.vs_uk": [
            ("I Tommy bevono il tè anche sotto tiro.", "The Tommies take tea even under fire."),
        ],
        "enemy.vs_usa": [
            ("Gli americani hanno benzina da buttare.", "The Americans have petrol to throw away."),
        ],
        "enemy.vs_ussr": [
            ("I russi non finiscono mai.", "There's no end to the Russians."),
        ],
        "enemy.vs_france": [
            ("I francesi? Cugini, dicevano.", "The French? Cousins, they used to say."),
        ],
        "officers": [
            ("Il colonnello mangia col piatto.", "The colonel eats off a plate."),
            ("Gli ordini li scrive chi sta al caldo.", "Orders are written by men who are warm."),
            ("Al comando hanno perfino il caffè.", "At headquarters they even have coffee."),
            ("Il tenente è buono. Ma è un ragazzo.", "The lieutenant's all right. But he's a boy."),
        ],
        "food": [
            ("Gallette. Ci rompi i denti.", "Hardtack. Break your teeth on it."),
            ("Scatoletta anche oggi.", "Tinned meat again today."),
            ("Il rancio arriva freddo, se arriva.", "The rations come cold, if they come."),
            ("Nella gavetta c'è più acqua che brodo.", "More water than broth in the mess tin."),
        ],
        "wait": [
            ("Aspettare. Sempre aspettare.", "Waiting. Always waiting."),
            ("Che facciamo qui? Niente.", "What are we doing here? Nothing."),
            ("La naia è questa: corri e aspetta.", "That's the army: run, then wait."),
        ],
        "idle.joker": [
            ("Io firmo la pace anche subito.", "I'd sign the peace this minute."),
            ("Scrivo al Duce: qui manca il vino.", "I'll write to the Duce: no wine here."),
            ("Vacanze pagate, dicevano.", "A paid holiday, they said."),
            ("Bel posto. Ci torno con la moglie.", "Nice spot. I'll bring the wife."),
        ],
        "idle.pious": [
            ("Domenica. A casa c'è la messa.", "Sunday. There's mass at home."),
            ("Il Signore ci vede anche qui.", "The Lord sees us here too."),
        ],
        "idle.grim": [
            ("Otto milioni di baionette, sì.", "Eight million bayonets, oh yes."),
            ("Finirà male. Ve lo dico io.", "It'll end badly. Mark my words."),
            ("Scarpe di cartone e bei discorsi.", "Cardboard boots and fine speeches."),
            ("Qualcuno ci guadagna. Non noi.", "Somebody's making money. Not us."),
        ],
        "idle.nervous": [
            ("Troppo tranquillo. Non mi piace.", "Too quiet. I don't like it."),
            ("Hai sentito anche tu?", "Did you hear it too?"),
        ],
        "idle.keen": [
            ("Pulisco il fucile un'altra volta.", "I'll clean my rifle once more."),
            ("La prossima volta li ributtiamo.", "Next time we'll throw them back."),
        ],
        "idle.homesick": [
            ("A quest'ora a casa si cena.", "They're having supper at home now."),
            ("Mi manca perfino il gallo.", "I even miss the rooster."),
            ("Quanti mesi che non vedo casa.", "So many months since I saw home."),
        ],
        "idle.vet": [
            ("Tieni asciutte le fasce, ragazzo.", "Keep your puttees dry, lad."),
            ("Dormi quando puoi. Sempre.", "Sleep when you can. Always."),
            ("La borraccia non si vuota mai.", "Never empty your canteen."),
            ("In Africa era peggio. O meglio.", "Africa was worse. Or better."),
        ],
        "idle.green": [
            ("È sempre così, al fronte?", "Is it always like this at the front?"),
            ("Come si capisce quando arrivano?", "How do you know when they're coming?"),
            ("Ma voi non avete paura?", "But aren't you afraid?"),
            ("Quando arriva la posta?", "When does the mail come?"),
        ],
        "joke": [
            ("Sai perché la galletta è quadrata?", "Know why hardtack is square?"),
            ("Il cuoco è un'arma segreta. Nostra?", "The cook's a secret weapon. Ours?"),
            ("Ho chiesto la licenza. Ridono ancora.", "I asked for leave. They're still laughing."),
            ("Il mulo ha più grado di me.", "The mule outranks me."),
        ],
        "groan": [
            ("Ma va' là.", "Oh, get away."),
            ("Questa era vecchia nel Quindici.", "That one was old in 1915."),
            ("Stai zitto e dormi.", "Shut up and sleep."),
            ("Fai ridere solo il mulo.", "Only the mule laughs at you."),
        ],
        "banter": [
            (("Che ne dici del rancio?", "What do you say to the rations?"),
             ("Dico che il mulo mangia meglio.", "I say the mule eats better.")),
            (("Quando ci danno il cambio?", "When are we relieved?"),
             ("Quando non ce n'è più bisogno.", "When there's no more need.")),
            (("Hai scritto a casa?", "Have you written home?"),
             ("Che scrivo? Che sto bene?", "And say what? That I'm well?")),
            (("Dicono che la guerra finisce presto.", "They say the war's over soon."),
             ("Lo dicevano anche a mio padre.", "They told my father that too.")),
            (("Tu cosa facevi, prima?", "What did you do, before?"),
             ("Il contadino. E lo rifarò.", "Farmed. And I will again.")),
            (("Hai visto il tenente?", "Have you seen the lieutenant?"),
             ("Guarda la carta. Al contrario.", "Looking at the map. Upside down.")),
            (("Ti ricordi il vino di casa?", "Remember the wine at home?"),
             ("Non parlarmi di vino.", "Don't talk to me of wine.")),
        ],
        # ------------------------------------------------------------ threads
        "th_letter": [
            ("Da tre settimane niente posta.", "Three weeks and no mail."),
            ("Oggi arriva la posta. Forse.", "The mail comes today. Maybe."),
            ("Ha scritto! {sweet} ha scritto!", "<She|He>'s written! {sweet} has written!"),
            ("La so a memoria, la lettera.", "I know the letter by heart."),
            ("Rispondo a {sweet}. Hai una matita?", "I'm answering {sweet}. Got a pencil?"),
        ],
        "th_boot": [
            ("La suola si stacca. Cartone.", "The sole's coming away. Cardboard."),
            ("L'ho legata col fil di ferro.", "I've tied it on with wire."),
            ("Ho una vescica grossa così.", "I've a blister this big."),
            ("Il furiere dice: scarpe non ce n'è.", "Quartermaster says: no boots."),
            ("Adesso cammino sul fil di ferro.", "Now I'm walking on the wire."),
        ],
        "th_song": [
            ("Ho in testa 'Mamma'. Da stamattina.", "I've 'Mamma' in my head. Since morning."),
            ("Ancora quella canzone. Non va via.", "That song again. It won't go."),
            ("La cantava mio fratello, 'Mamma'.", "My brother used to sing 'Mamma'."),
            ("Adesso la fischi anche tu, eh?", "Now you're whistling it too, eh?"),
            ("Va bene. La cantiamo piano.", "All right. We'll sing it quietly."),
        ],
        "th_grudge": [
            ("Il cuoco mi dà sempre il fondo.", "The cook always gives me the dregs."),
            ("Agli amici suoi, il mestolo pieno.", "For his friends, a full ladle."),
            ("Oggi glielo dico, al cuoco.", "Today I'll tell that cook."),
            ("Gliel'ho detto. Ha riso.", "I told him. He laughed."),
            ("Stasera, mestolo pieno. Ha capito.", "Tonight, a full ladle. He understood."),
        ],
        "th_charm": [
            ("Ho la medaglietta della Madonna.", "I've my medal of the Madonna."),
            ("Finché ce l'ho non mi prendono.", "While I have it they won't get me."),
            ("Dov'è? Dov'è la medaglietta?!", "Where is it? Where's my medal?!"),
            ("Era nella giubba. Dio, che paura.", "It was in my tunic. God, what a fright."),
            ("Adesso la porto cucita addosso.", "Now I've sewn it in."),
        ],
        # ------------------------------------------------------------ to the player
        "you_good": [
            ("Bravo. Hai fatto bene, prima.", "Well done. You did right, back there."),
            ("Con te ci vado volentieri.", "I'll go along with you gladly."),
            ("Hai del fegato, tu.", "You've got guts, you have."),
        ],
        "you_bad": [
            ("Tu stammi lontano.", "You keep away from me."),
            ("Con te vicino non mi fido.", "I don't feel safe with you near."),
            ("Bella figura, prima. Complimenti.", "Fine show, back there. Congratulations."),
        ],
        "you_nick": [
            ("Ecco {nick}.", "Here's {nick}."),
            ("Ehi, {nick}! Vieni qua.", "Hey, {nick}! Come here."),
        ],
        "you_new": [
            ("Tu sei quello nuovo?", "You're the new one?"),
            ("Stai dietro a me e guarda.", "Stay behind me and watch."),
        ],
        "greet": [
            ("Ciao. Siediti.", "Hello. Sit down."),
            ("Tutto tranquillo, per adesso.", "All quiet, for now."),
            ("Ah, sei tu.", "Ah, it's you."),
        ],
    },
    # ====================================================================================== French
    "fr": {
        # ------------------------------------------------------------ calls
        "s_contact": [
            ("Les voilà!", "There they are!"),
            ("Alerte! Ils arrivent!", "Stand to! They're coming!"),
            ("Ennemi devant!", "Enemy to the front!"),
            ("Ça bouge devant!", "Movement out front!"),
            ("Ils avancent!", "They're coming on!"),
            ("Je les vois! Là-bas!", "I see them! Over there!"),
        ],
        "s_contact.dir": [
            ("Ennemi {dir}!", "Enemy {dir}!"),
            ("Les voilà, {dir}!", "There they are, {dir}!"),
            ("Ça bouge {dir}!", "Movement {dir}!"),
            ("Fantassins {dir}!", "Infantry {dir}!"),
        ],
        "s_contact.second": [
            ("Je les vois aussi!", "I see them too!"),
            ("Ils sont combien?", "How many of them?"),
            ("Une section, au moins!", "A platoon at least!"),
            ("Où ça? Je vois rien!", "Where? I can't see a thing!"),
            ("Ils progressent par bonds!", "They're coming in bounds!"),
        ],
        "s_contact.night": [
            ("Qui va là?!", "Who goes there?!"),
            ("Des ombres! Ça remue!", "Shadows! Something's moving!"),
            ("J'ai entendu quelque chose!", "I heard something!"),
        ],
        "s_contact.whisper": [
            ("Chut... du monde devant.", "Ssh... somebody out front."),
            ("Bougez plus. On n'est pas seuls.", "Don't move. We're not alone."),
            ("Silence... je les entends.", "Quiet... I can hear them."),
        ],
        "s_contact.vs_germany": [
            ("Les Fritz!", "The Fritzes!"),
            ("V'là les Boches!", "Here come the Boches!"),
            ("Des Boches devant!", "Boches out front!"),
        ],
        "s_contact.vs_italy": [
            ("Les Italiens!", "The Italians!"),
            ("Voilà les Italiens!", "Here come the Italians!"),
        ],
        "s_mg": [
            ("Mitrailleuse! Baissez-vous!", "Machine gun! Get down!"),
            ("Une mitrailleuse! À plat ventre!", "A machine gun! Flat on your belly!"),
            ("Ils ont une mitrailleuse!", "They've got a machine gun!"),
        ],
        "s_mg.dir": [
            ("Mitrailleuse {dir}!", "Machine gun {dir}!"),
            ("La mitrailleuse est {dir}!", "The gun's {dir}!"),
        ],
        "s_sniper": [
            ("Tireur d'élite!", "Sharpshooter!"),
            ("Un tireur embusqué! Planquez-vous!", "A hidden rifleman! Take cover!"),
            ("Tireur isolé! Restez bas!", "Sniper! Keep low!"),
        ],
        "s_tank": [
            ("Les chars! Les chars!", "Tanks! Tanks!"),
            ("Des blindés!", "Armour!"),
            ("Un char! Le canon antichar!", "A tank! Get the anti-tank gun!"),
        ],
        "s_tank.named": [
            ("{tank}! {dir}!", "{tank}! {dir}!"),
            ("Un {tank}! Voilà un {tank}!", "A {tank}! A {tank} coming!"),
        ],
        "s_grenade": [
            ("Grenade! Couchez-vous!", "Grenade! Get down!"),
            ("Attention, grenade!", "Look out, grenade!"),
            ("Je lance une grenade!", "Throwing a grenade!"),
        ],
        "s_reload": [
            ("Je change de chargeur!", "Changing magazine!"),
            ("Rechargement!", "Reloading!"),
            ("Une seconde - je recharge!", "One second - reloading!"),
        ],
        "s_medic": [
            ("Un brancardier, vite!", "A stretcher-bearer, quick!"),
            ("Brancardiers! Par ici!", "Stretcher-bearers! Over here!"),
            ("Un blessé ici! À l'aide!", "Man wounded here! Help!"),
        ],
        "s_medic.again": [
            ("Brancardier! Pour l'amour de Dieu!", "Stretcher-bearer! For the love of God!"),
            ("Y a personne qui vient?! Au secours!", "Is nobody coming?! Help!"),
        ],
        "s_retreat": [
            ("En arrière!", "Get back!"),
            ("On décroche!", "We're pulling out!"),
            ("Repli! Repli!", "Fall back! Fall back!"),
        ],
        "s_attack": [
            ("On y va, les gars!", "Here we go, lads!"),
            ("Dehors! En avant!", "Up and out! Forward!"),
            ("Allez! Remuez-vous!", "Come on! Move yourselves!"),
        ],
        "s_attack.charge": [
            ("À la baïonnette!", "With the bayonet!"),
            ("Vive la France!", "Long live France!"),
            ("On les aura!", "We'll have them!"),
        ],
        "s_surrender": [
            ("Je me rends! Ne tirez pas!", "I surrender! Don't shoot!"),
            ("Assez! On se rend!", "Enough! We give up!"),
        ],
        # ------------------------------------------------------------ the noise of a fight
        "under_fire": [
            ("On nous tire dessus!", "They're shooting at us!"),
            ("Mais ils sont où?!", "But where are they?!"),
            ("Restez couchés, bon Dieu!", "Stay down, by God!"),
            ("Qui les voit? Qui les voit?!", "Who can see them? Who can see them?!"),
            ("Bon sang, ça vient d'où?!", "Hell, where's it coming from?!"),
            ("La tête! Baisse la tête!", "Your head! Keep your head down!"),
        ],
        "under_fire.mg": [
            ("Cette mitrailleuse nous cloue!", "That machine gun's nailing us down!"),
            ("C'est leur MG! À plat ventre!", "It's their MG! Flat on your belly!"),
        ],
        "under_fire.mortar": [
            ("Les mortiers! Ils nous ont repérés!", "Mortars! They've got our range!"),
            ("Ça tombe au mortier! Aux trous!", "Mortar bombs! Into the holes!"),
        ],
        "under_fire.arty": [
            ("L'artillerie! Tous aux abris!", "Artillery! Everybody under cover!"),
            ("Les 88! Planquez-vous!", "The 88s! Take cover!"),
        ],
        "under_fire.sniper": [
            ("Coup par coup... un tireur isolé.", "Single shots... it's a sniper."),
            ("Te lève pas - il nous guette!", "Don't get up - he's watching us!"),
        ],
        "under_fire.tank": [
            ("Le char nous tire dessus!", "The tank's firing on us!"),
            ("Écartez-vous du char! Il nous a vus!", "Away from the tank! It's seen us!"),
        ],
        "under_fire.vet": [
            ("Ils tirent haut. Restez couchés.", "They're shooting high. Stay down."),
            ("Du calme. Attendez la lueur.", "Easy. Wait for the flash."),
        ],
        "under_fire.green": [
            ("C'est sur nous qu'ils tirent?!", "Is it us they're shooting at?!"),
            ("Sergent! Qu'est-ce que je fais?!", "Sergeant! What do I do?!"),
        ],
        "under_fire.joker": [
            ("C'est à moi qu'ils en veulent!", "It's me they've got it in for!"),
            ("Et ma mère me voulait curé!", "And mother wanted me to be a priest!"),
        ],
        "under_fire.pious": [
            ("Sainte Vierge, gardez-moi.", "Holy Virgin, keep me."),
            ("Mon Dieu, pas aujourd'hui.", "Dear God, not today."),
        ],
        "under_fire.grim": [
            ("Je l'avais dit. Je l'avais dit.", "I said so. I said so."),
            ("Et nos canons? Ils dorment!", "And our guns? Asleep!"),
        ],
        "near_miss": [
            ("C'était moins une!", "That was a near thing!"),
            ("Bon Dieu, pas passé loin!", "Good God, that wasn't far off!"),
            ("Je l'ai sentie passer!", "I felt that one go by!"),
            ("Celle-là était pour moi!", "That one was meant for me!"),
        ],
        "pinned": [
            ("Je peux pas bouger!", "I can't move!"),
            ("On est cloués au sol!", "We're pinned to the ground!"),
            ("Impossible de lever la tête!", "Can't lift my head!"),
        ],
        "moving": [
            ("Je fonce!", "I'm off!"),
            ("Je fais mon bond!", "Making my bound!"),
            ("Je passe devant - couvrez!", "Going forward - cover me!"),
        ],
        "covering": [
            ("Vas-y! Je tire!", "Go! I'm firing!"),
            ("Je couvre! Cours!", "Covering! Run!"),
            ("Je m'en occupe - fonce!", "I've got it - go!"),
        ],
        "out_of_ammo": [
            ("J'ai plus une cartouche!", "I haven't a round left!"),
            ("Vide! Je suis à sec!", "Empty! I'm dry!"),
            ("Qui a des cartouches?!", "Who's got cartridges?!"),
        ],
        "last_mag": [
            ("Dernier chargeur!", "Last magazine!"),
            ("Il me reste un chargeur!", "I've one magazine left!"),
        ],
        "jam": [
            ("Enrayé!", "Jammed!"),
            ("Enrayé, nom d'un chien!", "Jammed, damn it!"),
            ("Le FM s'est encore enrayé!", "The light machine gun's jammed again!"),
        ],
        "got_him": [
            ("Touché!", "Hit him!"),
            ("Il est par terre!", "He's down!"),
            ("En plein dedans!", "Right on the mark!"),
            ("Celui-là se relèvera pas!", "That one's not getting up!"),
            ("Descendu!", "Brought him down!"),
            ("Y en a un qui tombe!", "One's gone down!"),
        ],
        "got_him.vet": [
            ("C'est fait.", "Done."),
            ("Un. Au suivant.", "One. Next."),
        ],
        "got_him.green": [
            ("Je l'ai touché... c'est moi!", "I hit him... it was me!"),
            ("Il est tombé... mon Dieu.", "He fell... my God."),
        ],
        "got_him.joker": [
            ("Bien le bonjour chez toi!", "My regards to the family!"),
            ("Encore un qui verra pas Paris!", "Another one who won't see Paris!"),
        ],
        "good_shot": [
            ("Beau coup de fusil!", "Fine shot!"),
            ("Bravo, tu l'as eu!", "Well done, you got him!"),
            ("T'as l'œil, mon gars!", "You've an eye, my lad!"),
        ],
        "missed": [
            ("Manqué!", "Missed!"),
            ("Zut, trop haut!", "Blast, too high!"),
        ],
        "shelling": [
            ("Ça arrive! À terre!", "Incoming! Get down!"),
            ("Aux trous! Aux trous!", "Into the holes! Into the holes!"),
            ("Ils nous arrosent au canon!", "They're hosing us with the guns!"),
            ("Couchez-vous! Celui-là est pour nous!", "Down! This one's for us!"),
            ("Restez planqués tant que ça dure!", "Stay under cover while it lasts!"),
        ],
        "shelling.vet": [
            ("Celui-là passe. Pas le suivant.", "This one's going over. Not the next."),
            ("Du gros calibre. Ouvre la bouche.", "Heavy stuff. Open your mouth."),
        ],
        "shelling.green": [
            ("Ça s'arrête quand? Ça s'arrête quand?!", "When does it stop? When does it stop?!"),
            ("On va tous y rester!", "We'll all be killed here!"),
        ],
        "panic": [
            ("Assez! Assez! J'en ai marre!", "Enough! Enough! I've had all I can take!"),
            ("Foutons le camp!", "Let's clear out!"),
            ("On est foutus!", "We're done for!"),
            ("Maman... oh maman...", "Mother... oh, mother..."),
        ],
        "steady": [
            ("Regarde-moi. Reste avec moi.", "Look at me. Stay with me."),
            ("Courage. Ça va passer.", "Courage. It'll pass."),
            ("Bouge pas. Respire doucement.", "Hold still. Breathe slowly."),
            ("T'es pas tout seul, compris?", "You're not alone, understand?"),
        ],
        "steady.nco": [
            ("Toi, tu restes ici avec moi.", "You're staying here with me."),
            ("Personne ne file. Ton fusil!", "Nobody runs. Mind your rifle!"),
        ],
        "nco_fire": [
            ("Levez la tête et tirez!", "Heads up and shoot!"),
            ("Ripostez!", "Return their fire!"),
            ("Mais tirez donc, nom de Dieu!", "Shoot, will you, for God's sake!"),
        ],
        "nco_spread": [
            ("Prenez vos distances!", "Take your distances!"),
            ("Vous groupez pas, bande d'ânes!", "Don't bunch up, you donkeys!"),
        ],
        "nco_up": [
            ("Debout là-dedans! On avance!", "On your feet! We're moving!"),
            ("Levez-vous! On reste pas là!", "Get up! We don't stay here!"),
            ("Allez, hop! Encore un bond!", "Come on, up! One more bound!"),
        ],
        "buddy_down": [
            ("{name} est par terre!", "{name} is down!"),
            ("Ils ont touché {name}!", "They've hit {name}!"),
            ("{name}! Réponds, {name}!", "{name}! Answer me, {name}!"),
        ],
        "buddy_dead": [
            ("{name} bouge plus...", "{name} isn't moving..."),
            ("{Il y est resté|Elle y est restée}. {name} y est {resté|restée}.", "{He|She}'s gone. {name} is gone."),
            ("Non, {name}, non...", "No, {name}, no..."),
        ],
        "comfort": [
            ("C'est pas grave, tu verras.", "It's nothing much, you'll see."),
            ("Bouge pas. Je te sors de là.", "Lie still. I'll get you out."),
            ("Courage, c'est la bonne blessure.", "Courage, it's the lucky wound."),
            ("Serre ma main.", "Squeeze my hand."),
        ],
        "medic_coming": [
            ("Je viens! Bouge pas!", "Coming! Don't move!"),
            ("Me voilà, je suis là!", "Here I am, I'm here!"),
            ("Tenez-{le|la}, j'arrive!", "Hold {him|her}, I'm coming!"),
        ],
        "hit_light": [
            ("Ils m'ont eu!", "They've winged me!"),
            ("Bon sang! Au bras!", "Blast! In the arm!"),
            ("Une égratignure!", "Only a scratch!"),
            ("Ça brûle, nom d'un chien!", "It burns, damn it!"),
        ],
        "hit_bad": [
            ("J'en ai pris une... c'est grave!", "I've stopped one... it's bad!"),
            ("Au secours! Me laissez pas!", "Help! Don't leave me!"),
            ("Je suis <blessé|blessée>! Brancardier!", "I'm wounded! Stretcher-bearer!"),
            ("Maman! Maman!", "Mother! Mother!"),
            ("Sortez-moi de là!", "Get me out of here!"),
        ],
        "bleeding": [
            ("Ça s'arrête pas... le sang...", "It won't stop... the blood..."),
            ("Je perds trop de sang!", "I'm losing too much blood!"),
        ],
        "dying": [
            ("Dites à ma femme...", "Tell my wife..."),
            ("Un peu d'eau... par pitié...", "A little water... for pity's sake..."),
            ("Je voudrais revoir la maison...", "I'd like to see home again..."),
            ("Jésus... mon Jésus...", "Jesus... my Jesus..."),
        ],
        "moan_weak": [
            ("Je suis <fatigué... si fatigué|fatiguée... si fatiguée>...", "I'm tired... so tired..."),
            ("Je sens plus mes jambes...", "I can't feel my legs..."),
            ("Y a quelqu'un...?", "Is anybody there...?"),
        ],
        "pray_fear": [
            ("Sainte Marie, mère de Dieu...", "Holy Mary, mother of God..."),
            ("Notre Père, qui êtes aux cieux...", "Our Father, who art in heaven..."),
        ],
        "curse": [
            ("Nom d'un chien!", "Damn and blast!"),
            ("Bon sang de bon sang!", "Hell and damnation!"),
            ("Les vaches!", "The swine!"),
            ("Saleté de guerre!", "Filthy war!"),
        ],
        "pow_taken": [
            ("Haut les mains!", "Hands up!"),
            ("Sortez! Les mains en l'air!", "Come out! Hands in the air!"),
            ("Bouge plus! Jette ton fusil!", "Stand still! Drop your rifle!"),
        ],
        "going_well": [
            ("Ils foutent le camp! On les tient!", "They're clearing out! We've got them!"),
            ("Ils lâchent! Dessus, dessus!", "They're giving way! At them!"),
            ("Ça marche, les gars!", "It's working, lads!"),
        ],
        "going_badly": [
            ("Ils sont trop nombreux!", "There are too many of them!"),
            ("Ils nous débordent!", "They're getting round us!"),
            ("On tiendra pas ici!", "We can't hold here!"),
        ],
        "after_fight": [
            ("Des blessés? Répondez!", "Anyone hit? Answer up!"),
            ("Comptez-vous! Qui manque?", "Count off! Who's missing?"),
            ("Vérifiez vos munitions.", "Check your ammunition."),
        ],
        "after_fight.reply": [
            ("Présent.", "Present."),
            ("Entier, sergent.", "In one piece, sergeant."),
            ("Toujours vivant.", "Still alive."),
        ],
        "cheer": [
            ("Elle est à nous!", "It's ours!"),
            ("Ils s'en vont! Hourra!", "They're going! Hurrah!"),
            ("On les a eus!", "We've beaten them!"),
        ],
        "ack": [
            ("Bien, sergent!", "Right, sergeant!"),
            ("Compris, j'y vais.", "Understood, going."),
            ("À vos ordres!", "At your orders!"),
        ],
        "ack.keen": [
            ("Tout de suite, sergent!", "At once, sergeant!"),
            ("J'en fais mon affaire!", "Leave it to me!"),
        ],
        "ack.grumble": [
            ("Oui, oui... toujours les mêmes.", "Yes, yes... always the same ones."),
            ("J'y vais, j'y vais. Quel métier.", "I'm going, I'm going. What a trade."),
            ("Facile à dire, de derrière.", "Easy to say from behind."),
        ],
        "ack.vet": [
            ("Ça va.", "All right."),
            ("Vu.", "Understood."),
        ],
        "ack.green": [
            ("Oui, sergent! Euh... par où?", "Yes, sergeant! Er... which way?"),
            ("Moi? Oui, oui, tout de suite!", "Me? Yes, yes, at once!"),
        ],
        "ack.tired": [
            ("Oui... une minute.", "Yes... a minute."),
            ("J'y vais. Si mes jambes veulent.", "Going. If my legs are willing."),
        ],
        # ------------------------------------------------------------ a quiet hour
        "rain": [
            ("Il flotte. Il manquait plus que ça.", "It's pouring. That's all we needed."),
            ("Trempé jusqu'aux os.", "Soaked to the bone."),
            ("Il pleut toujours sur la biffe.", "It always rains on the infantry."),
        ],
        "snow": [
            ("Encore de la neige.", "More snow."),
            ("Le pinard a gelé dans le bidon.", "The wine's frozen in the canteen."),
            ("Avec ces godillots, dans la neige...", "In these boots, in the snow..."),
        ],
        "heat": [
            ("Quelle chaleur de four.", "It's hot as an oven."),
            ("Des mouches, du sable et la soif.", "Flies, sand and thirst."),
            ("L'eau du bidon est bouillante.", "The canteen water's boiling."),
        ],
        "fog": [
            ("On voit rien dans ce brouillard.", "Can't see a thing in this fog."),
            ("Du brouillard. Bon pour les patrouilles.", "Fog. Good patrol weather."),
        ],
        "mud": [
            ("De la boue jusqu'aux genoux.", "Mud to the knees."),
            ("Cette terre, c'est que du caillou.", "This ground's nothing but stones."),
        ],
        "cold": [
            ("Il fait un froid de canard.", "It's bitter cold."),
            ("Je sens plus mes doigts.", "I can't feel my fingers."),
            ("On gèle sur pied, ici.", "A man freezes where he stands, here."),
        ],
        "night": [
            ("La nuit, tous les buissons bougent.", "At night every bush moves."),
            ("Elle finit jamais, cette nuit.", "It never ends, this night."),
            ("T'entends? ...Rien. Le vent.", "Hear that? ...Nothing. The wind."),
        ],
        "dawn": [
            ("Le jour se lève. Ouvrez l'œil.", "Daylight coming. Eyes open."),
            ("Encore une aube. On est toujours là.", "Another dawn. We're still here."),
        ],
        "hungry": [
            ("J'ai une faim de loup.", "I'm hungry as a wolf."),
            ("Rien dans le ventre depuis hier.", "Nothing in my belly since yesterday."),
            ("Je boufferais mes molletières.", "I could eat my puttees."),
        ],
        "tired": [
            ("Je dors debout.", "I'm asleep on my feet."),
            ("Trois nuits sans fermer l'œil.", "Three nights without closing an eye."),
            ("Si je m'assois, je me relève plus.", "If I sit down I'll never get up."),
        ],
        "home": [
            ("À {town}, c'est jour de marché.", "It's market day in {town}."),
            ("Qui fait les foins, sans moi?", "Who's getting the hay in, without me?"),
            ("À {town}, ils me croiront jamais.", "They'll never believe me in {town}."),
            ("Ma mère met un cierge tous les soirs.", "My mother lights a candle every evening."),
        ],
        "the_dead": [
            ("Hier on était douze.", "Yesterday there were twelve of us."),
            ("Sa place est encore chaude.", "His place is still warm."),
            ("Qui va écrire à sa mère?", "Who's going to write to his mother?"),
        ],
        "rumour": [
            ("Paraît qu'on est relevés demain.", "Seems we're relieved tomorrow."),
            ("Paraît qu'il y a des perms à Noël.", "Seems there's leave at Christmas."),
            ("Le vaguemestre dit qu'on remonte.", "The post corporal says we're going up."),
            ("On dit que les Américains arrivent.", "They say the Americans are coming."),
            ("Paraît que les Boches reculent partout.", "Seems the Boches are falling back all over."),
        ],
        "enemy": [
            ("Eux aussi, ils ont une mère.", "They've got mothers too."),
            ("En face, ils ont froid comme nous.", "Over there they're as cold as we are."),
        ],
        "enemy.vs_germany": [
            ("Les Boches, ça sait se battre.", "The Boches know how to fight."),
        ],
        "enemy.vs_italy": [
            ("Les Italiens? Ils voudraient rentrer.", "The Italians? They'd like to go home."),
        ],
        "officers": [
            ("L'état-major mange chaud, lui.", "The staff eat hot, they do."),
            ("Les ordres viennent de loin derrière.", "Orders come from a long way back."),
            ("Le lieutenant est brave. Un gamin.", "The lieutenant's a good sort. A boy."),
            ("Les planqués de l'arrière, tiens.", "The shirkers in the rear, I ask you."),
        ],
        "food": [
            ("Du singe. Encore du singe.", "Bully beef. Bully beef again."),
            ("Le pinard a un goût de bidon.", "The wine tastes of the can."),
            ("La soupe arrive froide, si elle arrive.", "The soup comes cold, if it comes."),
            ("Des biscuits durs comme du bois.", "Biscuits as hard as wood."),
        ],
        "wait": [
            ("Attendre. Toujours attendre.", "Waiting. Always waiting."),
            ("Qu'est-ce qu'on fiche ici?", "What the devil are we doing here?"),
            ("L'armée: on court, puis on attend.", "The army: you run, then you wait."),
        ],
        "idle.joker": [
            ("Moi, la paix, je la signe ce soir.", "Me, I'd sign the peace tonight."),
            ("Bel endroit. J'y amènerai ma femme.", "Nice spot. I'll bring the wife."),
            ("Je réclame: il manque du pinard.", "I'm complaining: we're short of wine."),
            ("Le voyage était offert, remarque.", "The trip was free, mind you."),
        ],
        "idle.pious": [
            ("C'est dimanche. Chez nous, la messe.", "It's Sunday. Mass, at home."),
            ("Le bon Dieu nous voit ici aussi.", "The good Lord sees us here too."),
        ],
        "idle.grim": [
            ("Ça finira mal. Je vous le dis.", "It'll end badly. I'm telling you."),
            ("On a le cafard et ils ont les chars.", "We've the blues and they've the tanks."),
            ("Y en a qui s'engraissent. Pas nous.", "Some are getting fat on it. Not us."),
            ("De beaux discours, et pas de bottes.", "Fine speeches, and no boots."),
        ],
        "idle.nervous": [
            ("Trop calme. J'aime pas ça.", "Too quiet. I don't like it."),
            ("T'as entendu, toi aussi?", "Did you hear it too?"),
        ],
        "idle.keen": [
            ("Je nettoie encore mon fusil.", "I'll clean my rifle again."),
            ("La prochaine fois, on les repousse.", "Next time we'll throw them back."),
        ],
        "idle.homesick": [
            ("À cette heure, chez nous, on soupe.", "They're at supper at home now."),
            ("J'ai le cafard, ce soir.", "I've the blues tonight."),
            ("Ça fait combien de mois, déjà?", "How many months is it now?"),
        ],
        "idle.vet": [
            ("Garde tes pieds au sec, petit.", "Keep your feet dry, lad."),
            ("Dors quand tu peux. Toujours.", "Sleep when you can. Always."),
            ("Vide jamais ton bidon.", "Never empty your canteen."),
            ("Mon père a fait Verdun. Il disait rien.", "My father was at Verdun. Said nothing."),
        ],
        "idle.green": [
            ("C'est toujours comme ça, au front?", "Is it always like this at the front?"),
            ("Comment on sait qu'ils arrivent?", "How do you know they're coming?"),
            ("Vous avez pas peur, vous?", "Aren't you afraid?"),
            ("Le courrier, il arrive quand?", "When does the mail come?"),
        ],
        "joke": [
            ("Tu sais pourquoi le singe est en boîte?", "Know why bully beef comes in a tin?"),
            ("Le cuistot, c'est une arme secrète.", "The cook's a secret weapon."),
            ("J'ai demandé une perm. Ils rient encore.", "I asked for leave. They're still laughing."),
            ("Le mulet a plus de galon que moi.", "The mule's got more rank than me."),
        ],
        "groan": [
            ("Oh, ça va, hein.", "Oh, give over."),
            ("Elle était vieille en Quatorze.", "That one was old in 1914."),
            ("Tais-toi et dors.", "Shut up and sleep."),
            ("Y a que le mulet que ça fait rire.", "Only the mule laughs at that."),
        ],
        "banter": [
            (("Qu'est-ce que tu dis de la soupe?", "What do you say to the soup?"),
             ("Je dis que le mulet mange mieux.", "I say the mule eats better.")),
            (("Quand est-ce qu'on est relevés?", "When are we relieved?"),
             ("Quand ça servira plus à rien.", "When it's no use any more.")),
            (("T'as écrit chez toi?", "Have you written home?"),
             ("Pour dire quoi? Que tout va bien?", "And say what? That all's well?")),
            (("Paraît que la guerre finit bientôt.", "Seems the war's over soon."),
             ("On l'a dit à mon père aussi.", "They told my father that too.")),
            (("Tu faisais quoi, dans le civil?", "What did you do, in civvy street?"),
             ("Paysan. Et j'y retourne.", "Farmed. And I'm going back to it.")),
            (("T'as vu le lieutenant?", "Have you seen the lieutenant?"),
             ("Il lit la carte. À l'envers.", "Reading the map. Upside down.")),
            (("Tu te rappelles le vin de chez nous?", "Remember the wine at home?"),
             ("Me parle pas de vin.", "Don't talk to me of wine.")),
        ],
        # ------------------------------------------------------------ threads
        "th_letter": [
            ("Trois semaines sans courrier.", "Three weeks and no mail."),
            ("Le vaguemestre passe aujourd'hui.", "The post corporal comes today."),
            ("<Elle|Il> a écrit! {sweet} a écrit!", "<She|He>'s written! {sweet} has written!"),
            ("Je la sais par cœur, sa lettre.", "I know <her|his> letter by heart."),
            ("Je réponds à {sweet}. T'as un crayon?", "I'm answering {sweet}. Got a pencil?"),
        ],
        "th_boot": [
            ("Ma semelle fout le camp.", "My sole's coming away."),
            ("Je l'ai rattachée au fil de fer.", "I've tied it on with wire."),
            ("J'ai une ampoule grosse comme ça.", "I've a blister this big."),
            ("Le fourrier dit: plus de godillots.", "Quartermaster says: no more boots."),
            ("Maintenant je marche sur le fil de fer.", "Now I'm walking on the wire."),
        ],
        "th_song": [
            ("J'ai 'La Madelon' dans la tête.", "I've 'La Madelon' in my head."),
            ("Encore cet air-là. Il part pas.", "That tune again. It won't go."),
            ("Mon père la chantait, 'La Madelon'.", "My father used to sing 'La Madelon'."),
            ("Tiens, tu la siffles aussi?", "Well now, you're whistling it too?"),
            ("Bon. On la chante tout bas.", "All right. We'll sing it quietly."),
        ],
        "th_grudge": [
            ("Le cuistot me sert le fond du bouteillon.", "The cook gives me the bottom of the pot."),
            ("Ses copains ont la louche pleine.", "His pals get a full ladle."),
            ("Aujourd'hui je lui dis, au cuistot.", "Today I'll tell that cook."),
            ("Je lui ai dit. Il a rigolé.", "I told him. He laughed."),
            ("Ce soir, louche pleine. Il a compris.", "Tonight, a full ladle. He understood."),
        ],
        "th_charm": [
            ("J'ai ma médaille de Lourdes.", "I've my medal from Lourdes."),
            ("Tant que je l'ai, ils m'auront pas.", "While I have it they won't get me."),
            ("Où elle est? Où est ma médaille?!", "Where is it? Where's my medal?!"),
            ("Dans ma capote. Bon Dieu, la frousse.", "In my greatcoat. God, what a fright."),
            ("Maintenant je l'ai cousue dedans.", "Now I've sewn it in."),
        ],
        # ------------------------------------------------------------ to the player
        "you_good": [
            ("Bien, tout à l'heure. Bravo.", "Good work, back there. Well done."),
            ("Avec toi, je marche.", "I'll go along with you."),
            ("T'as du cran, toi.", "You've got pluck, you have."),
        ],
        "you_bad": [
            ("Toi, reste loin de moi.", "You keep away from me."),
            ("Avec toi à côté, je suis pas tranquille.", "I'm not easy with you beside me."),
            ("Joli travail, tout à l'heure. Bravo.", "Pretty work, back there. Well done."),
        ],
        "you_nick": [
            ("Tiens, voilà {nick}.", "Well, here's {nick}."),
            ("Hé, {nick}! Viens par ici.", "Hey, {nick}! Come over here."),
        ],
        "you_new": [
            ("C'est toi, le nouveau?", "You're the new one?"),
            ("Reste derrière moi et regarde.", "Stay behind me and watch."),
        ],
        "greet": [
            ("Salut. Assieds-toi.", "Hello. Sit down."),
            ("Rien à signaler, pour l'instant.", "Nothing to report, for now."),
            ("Ah, c'est toi.", "Ah, it's you."),
        ],
    },
}

# The second round: what a long game is mostly made of - the wounded, the medic, and the housekeeping of a
# quiet hour - and more of the lines that carry most of the talk.
_MORE = {
    "it": {
        "feet": [
            ("Pulite i fucili. Adesso.", "Clean your rifles. Now."),
            ("Riempite le borracce finché si può.", "Fill your canteens while you can."),
            ("Scavate più fondo, quelle buche.", "Dig those holes deeper."),
            ("Niente luci. Neanche un fiammifero.", "No lights. Not even a match."),
            ("Fuori le fasce. Asciugate i piedi.", "Puttees off. Dry your feet."),
            ("Chi non è di guardia, dorma.", "Any man not on watch, sleep."),
        ],
        "pray": [
            ("Angelo di Dio, che sei il mio custode...", "Angel of God, my guardian dear..."),
            ("Signore, riportami a casa.", "Lord, bring me home."),
            ("Madonna mia, guarda i miei.", "Holy Mother, watch over my people."),
        ],
        "offer_smoke": [
            ("Vuoi fumare? Ho una Milit.", "Want a smoke? I've a Milit."),
            ("Prendi, ne ho ancora due.", "Take one, I've two left."),
            ("Mezza per uno. Accendi.", "Half each. Light up."),
            ("Ho del trinciato. Ti faccio una cicca?", "I've some shag. Roll you one?"),
        ],
        "thanks": [
            ("Grazie. Te la rendo.", "Thanks. I'll pay you back."),
            ("Che Dio te ne renda merito.", "God reward you for it."),
            ("Ci voleva proprio.", "I needed that."),
            ("Grazie, paesano.", "Thanks, countryman."),
        ],
        "trade_yes": [
            ("Va bene. Qua la mano.", "All right. Shake on it."),
            ("Ci sto.", "I'm in."),
            ("Fatto. E non ci ripensare.", "Done. And no second thoughts."),
        ],
        "letter_good": [
            ("È nato! È un maschio!", "He's born! It's a boy!"),
            ("Stanno tutti bene, a casa.", "They're all well at home."),
            ("Il raccolto è andato bene, dice.", "The harvest was good, she says."),
            ("Mio fratello è tornato. È vivo.", "My brother's come back. He's alive."),
        ],
        "letter_bad": [
            ("...Hanno bombardato il paese.", "...They've bombed the village."),
            ("...Il babbo è morto. A marzo.", "...Father's dead. In March."),
            ("...Non mi aspetta più.", "...<She|He> isn't waiting any more."),
        ],
        "photo": [
            ("Guarda. <Questa|Questo> è {sweet}.", "Look. This is {sweet}."),
            ("{sweet}. Ci sposiamo dopo la guerra.", "{sweet}. We'll marry after the war."),
        ],
        "shock": [
            ("Non fa più male...", "It doesn't hurt any more..."),
            ("Ho sonno... lasciatemi dormire...", "I'm sleepy... let me sleep..."),
            ("Che freddo... copritemi...", "So cold... cover me..."),
            ("È già sera...?", "Is it evening already...?"),
        ],
        "legs": [
            ("Le gambe! Non mi reggono!", "My legs! They won't hold me!"),
            ("Non riesco ad alzarmi!", "I can't get up!"),
            ("Portatemi con voi! Vi prego!", "Take me with you! I beg you!"),
        ],
        "resupplied": [
            ("Avete tutti le cartucce? Avanti!", "Everyone got cartridges? Forward!"),
            ("Giberne piene? Allora si va.", "Pouches full? Then we go."),
            ("Munizioni distribuite. In marcia!", "Ammunition's out. Move off!"),
        ],
        "medic_comfort": [
            ("Fermo, lasciami lavorare.", "Hold still, let me work."),
            ("Ho quasi finito. Stringi i denti.", "Nearly done. Grit your teeth."),
            ("L'ho vista peggio. Guarirai.", "I've seen worse. You'll mend."),
            ("Bravo. Adesso ti portiamo indietro.", "Good man. Now we'll get you back."),
        ],
        "mourn": [
            ("Addio, {name}.", "Farewell, {name}."),
            ("Lo dico io a tua madre, {name}.", "I'll tell your mother, {name}."),
        ],
        "souvenir": [
            ("Questo me lo tengo.", "I'm keeping this."),
            ("Un orologio. E cammina ancora.", "A watch. And still ticking."),
        ],
        "bleeding": [
            ("Fermatelo! Fermate il sangue!", "Stop it! Stop the blood!"),
            ("Una benda! Presto, una benda!", "A dressing! Quick, a dressing!"),
            ("Sono <tutto bagnato|tutta bagnata> di sangue...", "I'm wet through with blood..."),
        ],
        "hit_bad": [
            ("Mi hanno aperto in due!", "They've torn me open!"),
            ("Aiuto! Sono qui! Sono qui!", "Help! I'm here! I'm here!"),
            ("Dio, che male! Che male!", "God, the pain! The pain!"),
        ],
        "medic_coming": [
            ("Sto venendo! Tieni duro!", "I'm on my way! Hold on!"),
            ("Premi sulla ferita! Vengo!", "Press on the wound! Coming!"),
        ],
        "dying": [
            ("Un prete... chiamate un prete...", "A priest... call a priest..."),
            ("Dite a mio figlio che...", "Tell my son that..."),
        ],
        "s_tank": [
            ("Carri davanti! Carri!", "Tanks to the front! Tanks!"),
            ("Corazzati! Nelle buche!", "Armour! Into the holes!"),
        ],
        "s_medic": [
            ("Portaferiti! Di qua!", "Stretcher-bearer! This way!"),
            ("Un ferito grave! Presto!", "A man badly hit! Quick!"),
        ],
        "comfort": [
            ("Non guardare. Guarda me.", "Don't look at it. Look at me."),
            ("Sono qui. Non ti lascio.", "I'm here. I won't leave you."),
        ],
        "hit_light": [
            ("Niente, niente - di striscio!", "Nothing, nothing - it grazed me!"),
            ("Ahi! Mi ha sfiorato!", "Ow! That one clipped me!"),
        ],
        "s_contact": [
            ("Attenti! Davanti a noi!", "Look out! In front of us!"),
            ("Gente che si muove! Là!", "Men moving! There!"),
        ],
        "moan_weak": [
            ("Acqua... un sorso...", "Water... a sip..."),
            ("Non andate via...", "Don't go away..."),
        ],
    },
    "fr": {
        "feet": [
            ("Nettoyez vos fusils. Maintenant.", "Clean your rifles. Now."),
            ("Remplissez les bidons tant qu'on peut.", "Fill the canteens while we can."),
            ("Creusez-moi ces trous plus profond.", "Dig those holes deeper."),
            ("Pas de lumière. Pas une allumette.", "No lights. Not one match."),
            ("Déchaussez-vous. Séchez vos pieds.", "Boots off. Dry your feet."),
            ("Ceux qui sont pas de garde: dormez.", "Any man not on watch: sleep."),
        ],
        "pray": [
            ("Notre Père... donnez-nous aujourd'hui...", "Our Father... give us this day..."),
            ("Seigneur, ramène-moi chez nous.", "Lord, bring me home."),
            ("Sainte Vierge, veillez sur les miens.", "Holy Virgin, watch over my people."),
        ],
        "offer_smoke": [
            ("Tu fumes? J'ai des Gauloises.", "Smoke? I've some Gauloises."),
            ("Prends, il m'en reste deux.", "Take one, I've two left."),
            ("Moitié-moitié. Allume.", "Half each. Light up."),
            ("J'ai du gris. Je t'en roule une?", "I've some shag. Roll you one?"),
        ],
        "thanks": [
            ("Merci. Je te revaudrai ça.", "Thanks. I'll pay you back."),
            ("T'es un chic type.", "You're a decent sort."),
            ("Ça fait du bien.", "That does a man good."),
            ("Merci, vieux frère.", "Thanks, old brother."),
        ],
        "trade_yes": [
            ("Ça marche. Tope là.", "Done. Shake on it."),
            ("Je prends.", "I'll take it."),
            ("Vendu. Et pas de regrets.", "Sold. And no regrets."),
        ],
        "letter_good": [
            ("Il est né! C'est un garçon!", "He's born! It's a boy!"),
            ("Tout le monde va bien, chez nous.", "They're all well at home."),
            ("La moisson est rentrée, qu'elle dit.", "The harvest is in, she says."),
            ("Mon frère est rentré. Vivant.", "My brother's come home. Alive."),
        ],
        "letter_bad": [
            ("...Ils ont bombardé le village.", "...They've bombed the village."),
            ("...Le père est mort. En mars.", "...Father's dead. In March."),
            ("...<Elle|Il> m'attend plus.", "...<She|He> isn't waiting any more."),
        ],
        "photo": [
            ("Regarde. C'est {sweet}.", "Look. This is {sweet}."),
            ("{sweet}. On se marie après la guerre.", "{sweet}. We'll marry after the war."),
        ],
        "shock": [
            ("Ça fait plus mal...", "It doesn't hurt any more..."),
            ("J'ai sommeil... laissez-moi dormir...", "I'm sleepy... let me sleep..."),
            ("Qu'il fait froid... couvrez-moi...", "So cold... cover me..."),
            ("C'est déjà le soir...?", "Is it evening already...?"),
        ],
        "legs": [
            ("Mes jambes! Elles me portent plus!", "My legs! They won't hold me!"),
            ("J'arrive pas à me lever!", "I can't get up!"),
            ("Emmenez-moi! Je vous en supplie!", "Take me with you! I beg you!"),
        ],
        "resupplied": [
            ("Tout le monde a ses cartouches? En avant!", "Everyone got cartridges? Forward!"),
            ("Cartouchières pleines? Alors on part.", "Pouches full? Then we're off."),
            ("Munitions distribuées. En route!", "Ammunition's out. Move off!"),
        ],
        "medic_comfort": [
            ("Bouge pas, laisse-moi faire.", "Hold still, let me work."),
            ("J'ai presque fini. Serre les dents.", "Nearly done. Grit your teeth."),
            ("J'ai vu pire. Tu t'en tireras.", "I've seen worse. You'll pull through."),
            ("C'est bien. On te ramène à l'arrière.", "Good man. We're taking you back."),
        ],
        "mourn": [
            ("Adieu, {name}.", "Farewell, {name}."),
            ("Je le dirai à ta mère, {name}.", "I'll tell your mother, {name}."),
        ],
        "souvenir": [
            ("Ça, je le garde.", "I'm keeping this."),
            ("Une montre. Et elle marche encore.", "A watch. And still ticking."),
        ],
        "bleeding": [
            ("Arrêtez ça! Arrêtez le sang!", "Stop it! Stop the blood!"),
            ("Un pansement! Vite, un pansement!", "A dressing! Quick, a dressing!"),
            ("Je suis <tout mouillé|toute mouillée> de sang...", "I'm wet through with blood..."),
        ],
        "hit_bad": [
            ("Ils m'ont ouvert en deux!", "They've torn me open!"),
            ("Par ici! Je suis là! Je suis là!", "Over here! I'm here! I'm here!"),
            ("Bon Dieu, que ça fait mal!", "Good God, how it hurts!"),
        ],
        "medic_coming": [
            ("Je viens! Tiens le coup!", "I'm on my way! Hold on!"),
            ("Appuie sur la plaie! J'arrive!", "Press on the wound! Coming!"),
        ],
        "dying": [
            ("Un prêtre... appelez un prêtre...", "A priest... call a priest..."),
            ("Dites à mon fils que...", "Tell my son that..."),
        ],
        "s_tank": [
            ("Chars devant! Chars!", "Tanks to the front! Tanks!"),
            ("Les blindés! Aux trous!", "Armour! Into the holes!"),
        ],
        "s_medic": [
            ("Brancardier! Par là!", "Stretcher-bearer! This way!"),
            ("Un blessé grave! Vite!", "A man badly hit! Quick!"),
        ],
        "comfort": [
            ("Regarde pas. Regarde-moi.", "Don't look at it. Look at me."),
            ("Je suis là. Je te quitte pas.", "I'm here. I won't leave you."),
        ],
        "hit_light": [
            ("Rien, rien - ça m'a frôlé!", "Nothing, nothing - it grazed me!"),
            ("Aïe! Celle-là m'a effleuré!", "Ow! That one clipped me!"),
        ],
        "s_contact": [
            ("Attention! Devant nous!", "Look out! In front of us!"),
            ("Des hommes qui bougent! Là!", "Men moving! There!"),
        ],
        "moan_weak": [
            ("De l'eau... une gorgée...", "Water... a sip..."),
            ("Partez pas...", "Don't go away..."),
        ],
    },
}
for _lg, _tbl in _MORE.items():
    for _key, _lines in _tbl.items():
        LINES[_lg].setdefault(_key, []).extend(_lines)
