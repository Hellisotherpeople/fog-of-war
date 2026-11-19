"""The third round for the Italians and the French: a leader and what his men make of him, a tank's crew
shouting down the intercom as she is hit, the landings (the Italians stood on those beaches), more of what
comrades say unprompted, and the asking and giving of bread, water and sleep.

Each entry is (the line as he says it, the English a wartime film would put under it).  {n} is a surname
(or, for the look-out, a number), {where} a stretch of beach, {dir} where, {name} a man, {nick} his nickname.
"""
from __future__ import annotations

LINES = {
    # ====================================================================================== Italian
    "it": {
        # ------------------------------------------------------------ a leader, and what his men make of him
        "lead_frontal": [
            ("Su! Dritti addosso! Seguitemi!", "Up! Straight at them! Follow me!"),
            ("Lasciate stare la mitraglia - avanti!", "Never mind the gun - forward!"),
            ("In piedi tutti! Si va dentro!", "On your feet! We're going in!"),
        ],
        "lead_freeze": [
            ("Giù! State... state giù!", "Stay down! Just - stay down!"),
            ("Aspettate. Aspettiamo gli ordini.", "Wait. We wait for orders."),
            ("Nessuno si muova!", "Nobody move!"),
        ],
        "lead_bolt": [
            ("Indietro! Indietro tutti!", "Back! Everybody back!"),
            ("Qui non si resta - via, fuori!", "We can't stay here - get out!"),
            ("Ripiegate! Ripiegate subito!", "Pull back! Pull back now!"),
        ],
        "lead_bunch": [
            ("Serrate! Serrate su di me!", "Close up! Close up on me!"),
            ("Restate uniti! Vicino a me!", "Keep together! Near me!"),
            ("Non allargatevi - state con me!", "Don't spread out - stay with me!"),
        ],
        "men_doubt": [
            ("{Quello|Quella} ci fa ammazzare tutti.", "{He|She}'ll get us all killed."),
            ("Chi gliel'ha data, una squadra?", "Who gave {him|her} a section?"),
            ("Un'altra così e io non mi alzo.", "Another like that and I'm not getting up."),
        ],
        "men_trust": [
            ("Sa il fatto suo, {quello|quella}.", "{He|She} knows {his|her} business, that one."),
            ("State con {lui|lei}. Ci porta fuori.", "Stick with {him|her}. {He|She}'ll get us out."),
            ("Te l'avevo detto che ci girava attorno.", "Told you {he|she}'d get us round it."),
        ],
        "o_halfhearted": [
            ("Ci proviamo. Se proprio si deve.", "We'll try it. If we must."),
            ("Signorsì. ...Adesso vuol dire adesso?", "Yes, sir. ...Now means now?"),
            ("Andiamo. Ma non si aspetti molto.", "We'll go. Don't expect much."),
        ],
        "about_leader_fine": [
            ("{n}? {Il|La} migliore. Se uno ci tira fuori di qui, è {lui|lei}.",
             "{n}? Best there is. If anybody gets us out of this, {he|she} will."),
            ("Con {n} vado dovunque. Non ci spreca per niente.",
             "I'd follow {n} anywhere. {He|She} doesn't spend us for nothing."),
            ("{n} mangia per {ultimo|ultima} e esce per {primo|prima}. Basta questo.",
             "{n} eats last and goes out first. That says it."),
        ],
        "about_leader_ok": [
            ("{n} va bene. Sa il mestiere. Non rischia se non deve.",
             "{n}'s all right. Knows {his|her} job. Doesn't take chances {he|she} doesn't have to."),
            ("{n}? Può andare. Ne ho avuti di peggio.", "{n}? {He|She}'ll do. I've had worse."),
            ("{n} non è un genio. Ma ti riporta indietro.", "{n}'s no genius. But {he|she} brings you back."),
        ],
        "about_leader_bad": [
            ("{n} ci fa ammazzare tutti. Tienilo per te.",
             "{n}'s going to get us all killed. Keep that to yourself."),
            ("Chiedi a quelli che ha già perso, cosa pensano di {n}.",
             "Ask the ones {he|she}'s already lost what they think of {n}."),
            ("Con {n} davanti, io guardo sempre dove scappare.",
             "With {n} in front, I always look for the way out."),
        ],
        "about_leader_overpromoted": [
            ("{n} era un buon caporale. Dovevano {lasciarlo|lasciarla} caporale.",
             "{n} was a good corporal. They should have left {him|her} one."),
            ("{n} guarda la carta come fosse scritta in turco.",
             "{n} looks at the map as if it were written in Turkish."),
            ("{n} con quattro uomini era {bravo|brava}. Con dodici si perde.",
             "{n} was fine with four men. With twelve {he|she}'s lost."),
        ],
        "about_leader_appointee": [
            ("{n} conosce qualcuno alla divisione. Così ci ha avuti.",
             "{n} knows somebody at division. That's how {he|she} got us."),
            ("{n} un mese fa stava a una scrivania. Si vede.",
             "{n} had a desk a month ago. You can tell."),
            ("{n} ha uno zio al ministero. Il resto non l'ha imparato.",
             "{n} has an uncle at the ministry. The rest {he|she} never learned."),
        ],
        "about_leader_coward": [
            ("L'hai notato? {n} non è mai dove si spara.",
             "You notice {n} is never where the firing is?"),
            ("Al primo colpo {n} è {il primo a terra e l'ultimo|la prima a terra e l'ultima} in piedi.",
             "First round over, {n} is the first one down and the last one up."),
            ("{n} comanda benissimo. Dal fondo della buca.",
             "{n} commands very well. From the bottom of the hole."),
        ],
        "about_leader_drunk": [
            ("{Annusagli|Annusale} il fiato, prima di seguire {n}.",
             "Smell {his|her} breath before you follow {n}."),
            ("Nella borraccia di {n} non c'è acqua. Lo sanno tutti.",
             "{n}'s canteen isn't water. Everybody knows it."),
            ("{n} la mattina trema. La grappa, non la paura.",
             "{n} shakes in the morning. The grappa, not fear."),
        ],
        "about_leader_martinet": [
            ("{n} ci ha fatto lucidare i bottoni prima dell'attacco.",
             "{n} had us polishing buttons the night before the attack."),
            ("Con {n} conta il regolamento, non il terreno.",
             "With {n} it's the regulations, whatever the ground says."),
            ("{n} ci porta sulla mitraglia in fila per due.",
             "{n} will march us onto the gun in column of twos."),
        ],
        "about_leader_glory": [
            ("{n} vuole la medaglia. Gliela paghiamo noi.",
             "{n} wants a medal. We're how {he|she} gets it."),
            ("{n} ci offre volontari per tutto. {Il primo non è mai lui|La prima non è mai lei}.",
             "{n} volunteers us for everything. {He|She}'s not the one who goes first."),
            ("{n} sogna il bollettino. Col suo nome, non coi nostri.",
             "{n} dreams of the communiqué. {His|Her} name on it, not ours."),
        ],
        "about_leader_cynic": [
            ("Sono tutti uguali. {Lui|Lei} obbedisce e noi moriamo.",
             "They're all the same. {He|She}'ll do as {he|she}'s told and we'll do the dying."),
            ("{n} o un altro, che cambia? La buca è la stessa.",
             "{n} or another, what's the difference? The hole's the same."),
            ("Un sergente vale l'altro. Il rancio no.",
             "One sergeant's as good as another. The rations aren't."),
        ],
        "repute_natural": [
            ("Dicono che è {il miglior tiratore|la miglior tiratrice} della compagnia. E sta {zitto|zitta}.",
             "They say {he|she}'s the best shot in the company, and {he|she} never says a word about it."),
            ("La squadra racconta già storie su di {lui|lei}. Quasi tutte vere.",
             "The section tells stories about {him|her} already. Most of them are true."),
            ("È {nato|nata} soldato, dicono. E non se ne vanta.",
             "A born soldier, they say. And {he|she} doesn't boast of it."),
        ],
        "repute_dud": [
            ("La squadra {lo|la} tiene dove non può far danni.",
             "The section keeps {him|her} where {he|she} can't hurt anybody."),
            ("Dicono che al primo colpo ha chiuso gli occhi. E li tiene chiusi.",
             "They say {he|she} closed {his|her} eyes the first time {he|she} fired, and hasn't opened them since."),
            ("Quando si spara, gli altri fanno anche la sua parte.",
             "When the shooting starts, the others do {his|her} share as well."),
        ],
        "repute_leader": [
            ("I suoi uomini {lo|la} seguirebbero in mare.", "{His|Her} men would follow {him|her} into the sea."),
            ("Dicono che la sua squadra ha perso meno uomini di tutte.",
             "They say {his|her} section has lost fewer men than any other."),
            ("Quando parla {lui|lei}, stanno zitti anche i vecchi.",
             "When {he|she} speaks, even the old hands are quiet."),
        ],
        "repute_hopeless": [
            ("I suoi non si fidano. Si vede da come si alzano piano.",
             "{His|Her} own men don't trust {him|her}. You can see it in how slowly they get up."),
            ("La squadra {gli|le} ha dato un nome. Non glielo dice in faccia.",
             "The section has a name for {him|her}. Not to {his|her} face."),
            ("Dicono che i suoi uomini chiedono tutti il trasferimento.",
             "They say {his|her} men are all asking for a transfer."),
        ],
        "repute_killer": [
            ("Ne ha fatti fuori più di tutti, qui. Nessuno {gli|le} chiede niente.",
             "{He|She} has more of them to {his|her} name than anyone here. Nobody asks {him|her} about it."),
            ("Dicono che non li conta più. E dorme bene.",
             "They say {he|she}'s stopped counting. And sleeps well."),
            ("Con {lui|lei} la gente parla piano. Sanno quello che ha fatto.",
             "Men speak softly around {him|her}. They know what {he|she}'s done."),
        ],
        # ------------------------------------------------------------ a tank's crew, down the intercom
        "v_stall": [
            ("Si è spento! Lo rimetto in moto.", "She's stalled! Starting her again."),
            ("Motore fermo! Riavvio!", "Engine's stopped! Restarting!"),
        ],
        "v_gun_runback": [
            ("Ha rinculato e non torna - il pezzo è finito!", "She's run back and stayed back - the gun's finished!"),
            ("La canna è rimasta indietro! Pezzo fuori uso!", "The barrel's stayed back! Gun's out of action!"),
        ],
        "v_track_out_l": [
            ("Cingolo sinistro andato! Non ci muoviamo più!", "Track's gone, left side! We're not going anywhere!"),
            ("Abbiamo perso il cingolo sinistro!", "We've lost the left track!"),
        ],
        "v_track_out_r": [
            ("Cingolo destro andato! Non ci muoviamo più!", "Track's gone, right side! We're not going anywhere!"),
            ("Abbiamo perso il cingolo destro!", "We've lost the right track!"),
        ],
        "v_track_out": [
            ("Cingolo andato! Non ci muoviamo più!", "Track's gone! We're not going anywhere!"),
            ("Siamo scingolati! Fermi qui!", "We've thrown a track! Stuck here!"),
        ],
        "v_track_hit": [
            ("Colpito il rotolamento - si trascina!", "Running gear's hit - she's dragging!"),
            ("Il cingolo sbatte! Tira da una parte!", "The track's flapping! She's pulling to one side!"),
        ],
        "v_engine_out": [
            ("Il motore è andato!", "Engine's gone!"),
            ("Motore morto!", "Engine's dead!"),
        ],
        "v_engine_hit": [
            ("Motore colpito - gira male!", "Engine's hit - she's running rough!"),
            ("Il motore perde colpi!", "The engine's missing!"),
        ],
        "v_trans_out": [
            ("Trasmissione sfasciata - non si muove!", "Transmission's smashed - she won't move!"),
            ("Il cambio è a pezzi! Siamo fermi!", "Gearbox is in pieces! We're stopped!"),
        ],
        "v_trans_hit": [
            ("Il cambio è bloccato in prima!", "Gearbox is jammed in low!"),
            ("Non entra più la marcia!", "She won't take a gear!"),
        ],
        "v_rad_out": [
            ("Radiatore bucato - se si va, bolle!", "Radiator's holed - she'll boil if we drive her!"),
            ("Il radiatore è un colabrodo!", "The radiator's a sieve!"),
        ],
        "v_rad_hit": [
            ("Perdiamo acqua!", "We're losing water!"),
            ("L'acqua se ne va dal radiatore!", "Water's running out of the radiator!"),
        ],
        "v_gun_out": [
            ("Il pezzo è fuori uso!", "The gun's knocked out!"),
            ("Il cannone non spara più!", "The gun won't fire any more!"),
        ],
        "v_gun_hit": [
            ("Pezzo danneggiato - il rinculo non va!", "Gun's damaged - the recoil's all wrong!"),
            ("Il cannone ha preso una botta!", "The gun's taken a knock!"),
        ],
        "v_turret_out": [
            ("Torretta bloccata!", "Turret's jammed!"),
            ("La torretta non gira più!", "The turret won't turn!"),
        ],
        "v_turret_hit": [
            ("La ralla è incastrata - giro a mano!", "Ring's fouled - cranking by hand!"),
            ("La torretta gratta! Vado di manovella!", "The turret's grinding! I'm on the handle!"),
        ],
        "v_traverse": [
            ("Il brandeggio è morto - giro a mano!", "Traverse is dead - cranking by hand!"),
            ("Niente brandeggio! A manovella!", "No traverse! On the handle!"),
        ],
        "v_sight_out": [
            ("Il cannocchiale è in pezzi - punto sulla canna!", "Sight's smashed - I'm laying over the barrel!"),
            ("Non ho più il puntamento!", "I've lost my sight!"),
        ],
        "v_sight_hit": [
            ("Il cannocchiale è incrinato!", "Sight's cracked!"),
            ("Vedo doppio nel puntamento!", "The sight's showing double!"),
        ],
        "v_optics_out": [
            ("Gli iposcopi sono andati - sono <cieco|cieca>!", "Periscopes are gone - I'm blind in here!"),
            ("Non vedo più fuori!", "I can't see out!"),
        ],
        "v_optics_hit": [
            ("L'iposcopio è incrinato!", "Periscope's cracked!"),
            ("Mi hanno rotto un vetro!", "They've broken one of my glasses!"),
        ],
        "v_radio_out": [
            ("La radio è morta!", "Radio's dead!"),
            ("La radio tace!", "The set's gone silent!"),
        ],
        "v_radio_hit": [
            ("L'antenna è andata!", "The aerial's gone!"),
            ("Ci hanno portato via l'antenna!", "They've shot away the aerial!"),
        ],
        "v_fuel": [
            ("Serbatoio bucato - sento la benzina!", "Fuel tank's holed - I can smell petrol!"),
            ("Perdiamo carburante!", "We're losing fuel!"),
        ],
        "v_ammo": [
            ("Colpiti alle riservette!", "Hit in the racks!"),
            ("Hanno preso i colpi! Le riservette!", "They've hit the rounds! The racks!"),
        ],
        "v_mg_out": [
            ("La mitragliatrice è fuori uso!", "Machine gun's out!"),
            ("La Breda non spara più!", "The Breda won't fire!"),
        ],
        "v_burning": [
            ("Bruciamo! Fuori! Fuori!", "We're burning! Get out! Get out!"),
            ("Siamo in fiamme! Tutti fuori!", "We're on fire! Everybody out!"),
        ],
        "v_fire_engine": [
            ("Fuoco al motore!", "Fire in the engine!"),
            ("Brucia il vano motore!", "The engine bay's burning!"),
        ],
        "v_fire_fuel": [
            ("Il carburante ha preso fuoco!", "Fuel's alight!"),
            ("Brucia la benzina!", "The petrol's burning!"),
        ],
        "v_fire_racks": [
            ("Le riservette fumano!", "The racks are smouldering!"),
            ("C'è fumo dai colpi!", "There's smoke coming off the rounds!"),
        ],
        "v_fire_deck": [
            ("Bruciamo sul cofano di dietro!", "We're alight on the back deck!"),
            ("Fiamme sopra il motore, fuori!", "Flames on top of the engine, outside!"),
        ],
        "v_fire": [
            ("Al fuoco!", "Fire!"),
            ("Fuoco a bordo!", "Fire aboard!"),
        ],
        "v_fire_out": [
            ("Il fuoco è spento!", "Fire's out!"),
            ("Spento! È spento!", "Out! It's out!"),
        ],
        "v_hatch_hull": [
            ("Il mio portello è bloccato!", "My hatch is jammed!"),
            ("Non si apre il portello!", "The hatch won't open!"),
        ],
        "v_hatch_turret": [
            ("Il portello di torretta non si muove!", "The turret hatch won't shift!"),
            ("La botola è incastrata!", "The top hatch is stuck!"),
        ],
        "v_fuel_gone": [
            ("Finito il carburante - è colato via tutto.", "That's the last of the fuel - it's all run out of her."),
            ("Serbatoi asciutti. Non resta una goccia.", "Tanks are dry. Not a drop left."),
        ],
        "v_seized": [
            ("Ha grippato. Il motore è andato.", "She's seized solid. That's the engine."),
            ("Motore grippato. Non c'è niente da fare.", "Engine's seized. Nothing to be done."),
        ],
        "v_boiling": [
            ("Bolle - il motore perde potenza!", "She's boiling - the engine's losing power!"),
            ("L'acqua bolle! Non tira più!", "The water's boiling! She's got no pull!"),
        ],
        "tank_bail": [
            ("Abbandonare il carro!", "Abandon the tank!"),
            ("Equipaggio fuori! Svelti!", "Crew out! Quick!"),
        ],
        "tank_fire": [
            ("Fiamme! Tutti fuori dal carro!", "Flames! Everybody out of the tank!"),
            ("Brucia tutto - saltate fuori!", "She's all alight - jump for it!"),
        ],
        # ------------------------------------------------------------ a landing from the sea
        "land_coxswain": [
            ("Giù dalla mia barca! Torno per l'altra ondata.", "Off my boat! I'm going back for the next wave."),
            ("Fuori! Fuori tutti! Devo tornare indietro!", "Out! Everybody out! I've got to go back!"),
            ("In acqua, forza! Qui non ci resto!", "Into the water, come on! I'm not staying here!"),
            ("Rampa giù! Sbarcate!", "Ramp's down! Get ashore!"),
        ],
        "land_beachmaster": [
            ("Via dalla spiaggia! All'uscita - muoversi!", "Get off the beach! Up to the exit - move!"),
            ("Non fermatevi sulla sabbia! Avanti!", "Don't stop on the sand! Keep going!"),
            ("Sgombrate la riva! Arriva altra gente!", "Clear the shore! More men coming in!"),
            ("Su, verso le dune! Qui si muore!", "Up, to the dunes! Men die here!"),
        ],
        "land_no_fire": [
            ("Negativo. È in mezzo ai nostri. Non sparo.",
             "Negative. That is inside our own troops. Will not fire."),
            ("Negativo. Troppo vicino alle nostre truppe.", "Negative. Too close to our own troops."),
            ("Tiro rifiutato. Lì ci sono i nostri.", "Fire refused. Our own men are there."),
            ("Non posso tirare. Siete troppo sotto.", "Cannot fire. You are too close in."),
        ],
        "land_lookout": [
            ("{n} barche in fila, vengono su {where}!", "{n} boats in line, coming in on {where}!"),
            ("Mezzi da sbarco! {n}, davanti a {where}!", "Landing craft! {n} of them, off {where}!"),
            ("Ne conto {n}! Puntano su {where}!", "I count {n}! Heading for {where}!"),
            ("Sbarcano! {n} barconi verso {where}!", "They're landing! {n} barges making for {where}!"),
        ],
        # ------------------------------------------------------------ comrades
        "c_warn": [
            ("Guardati! {dir}!", "Watch yourself! {dir}!"),
            ("Occhio! Uno di loro {dir}!", "Look out! One of them {dir}!"),
        ],
        "c_warn_sniper": [
            ("Giù! Un cecchino {dir}!", "Down! A sniper {dir}!"),
            ("C'è un tiratore {dir}! Non alzarti!", "There's a marksman {dir}! Don't get up!"),
        ],
        "c_warn_mg": [
            ("Mitraglia {dir}! Ti tiene sotto tiro!", "Machine gun {dir}! It's got you covered!"),
            ("Non di lì! Mitragliatrice {dir}!", "Not that way! Machine gun {dir}!"),
        ],
        "c_warn_tank": [
            ("Carro {dir}! Ti ha visto!", "Tank {dir}! He's seen you!"),
            ("Via di lì! Un carro {dir}!", "Get away from there! A tank {dir}!"),
        ],
        "c_go": [
            ("Muoviti! Li tengo giù io!", "Move! I'll keep their heads down!"),
            ("Ora! Vai, vai!", "Now! Go, go!"),
        ],
        "c_arc": [
            ("Carica con calma. Davanti guardo io.", "Load steady. I'm watching the front."),
            ("Il tuo lato è mio. Ricarica!", "Your side's mine. Reload!"),
        ],
        "c_mag": [
            ("Cartucce! Al volo!", "Cartridges! Catch!"),
            ("Tieni, munizioni! Te le lancio!", "Here, ammunition! Throwing it over!"),
        ],
        "c_drag": [
            ("Su, ti tiro dentro!", "Come on, I'm pulling you in!"),
            ("Tieniti a me! Andiamo al coperto!", "Hold on to me! We're going under cover!"),
        ],
        "c_stay": [
            ("Non ti mollo. Sono qua.", "I won't let go of you. I'm here."),
            ("Fermo. Resto finché vengono.", "Still. I'm staying till they come."),
        ],
        "c_smoke": [
            ("C'è il fumo! Via adesso!", "The smoke's up! Go now!"),
            ("Fumogeno! Tornate indietro!", "Smoke! Get back!"),
        ],
        "c_pair": [
            ("Vengo con te!", "I'm coming with you!"),
            ("Ti sto dietro!", "I'm right behind you!"),
        ],
        "c_gun": [
            ("Alla mitraglia ci vado io!", "I'll take the machine gun!"),
            ("L'arma è mia! Dammi munizioni!", "The gun's mine! Give me ammunition!"),
        ],
        "c_rally": [
            ("Va avanti da {solo|sola}! Su, tutti!", "{He|She}'s going on alone! Up, all of you!"),
            ("Non {lasciatelo solo|lasciatela sola}! Avanti!", "Don't leave {him|her} alone! Forward!"),
        ],
        "c_grudge": [
            ("Toh. Prendi e taci.", "There. Take it and be quiet."),
            ("Sì, sì. Eccoti servito.", "Yes, yes. There you are."),
        ],
        "c_shirk": [
            ("A {lui|lei} non do niente.", "I'm giving {him|her} nothing."),
            ("Che ci pensi un altro, a {quello|quella}.", "Let somebody else see to that one."),
        ],
        "c_food": [
            ("Ho una galletta in più. Prendi.", "I've a spare biscuit. Take it."),
            ("Mangia, va'. Facciamo a metà.", "Eat, go on. We'll go halves."),
        ],
        "c_water": [
            ("Tieni la borraccia. Piano, però.", "Here's the canteen. Slowly, mind."),
            ("Hai sete? Un sorso ce l'ho.", "Thirsty? I've a mouthful left."),
        ],
        "c_wound": [
            ("Quella benda è da rifare. Vieni.", "That dressing needs doing again. Come here."),
            ("Fa' vedere la ferita. Fermo.", "Let me see the wound. Still."),
        ],
        "c_dig": [
            ("Riposa. Adesso scavo io.", "Rest. I'll dig now."),
            ("Passami la vanga, hai le mani rotte.", "Hand me the spade, your hands are raw."),
        ],
        "c_stag": [
            ("Veglio io. Tu chiudi gli occhi.", "I'll keep watch. You close your eyes."),
            ("Faccio io la prima guardia. Dormi.", "I'll stand the first guard. Sleep."),
        ],
        "c_wake": [
            ("Ehi. Sveglia. Tocca a te.", "Hey. Wake up. Your turn."),
            ("Su, è il tuo turno. Niente di nuovo.", "Up, it's your turn. Nothing new."),
        ],
        "c_tip": [
            ("Il fucile si pulisce prima di dormire.", "Clean your rifle before you sleep."),
            ("Non bere tutto subito. Mai.", "Don't drink it all at once. Ever."),
        ],
        "c_story": [
            ("È {tornato indietro a prenderlo. Da solo|tornata indietro a prenderlo. Da sola}.", "{He|She} went back to fetch him. Alone."),
            ("Lo sai cos'ha fatto, {quello|quella} là?", "Do you know what that one did?"),
        ],
        "c_story_nick": [
            ("{Lo|La} chiamano tutti {nick}, ormai.", "Everybody calls {him|her} {nick} by now."),
            ("{Quello|Quella} è {nick}. Ne avrai sentito parlare.", "That's {nick}. You'll have heard of {him|her}."),
        ],
        "c_shame": [
            ("Ci ha piantati lì ed è {sparito|sparita}.", "{He|She} left us there and vanished."),
            ("Se l'è data a gambe. {L'abbiamo visto|L'abbiamo vista} tutti.", "{He|She} took to {his|her} heels. We all saw it."),
        ],
        "c_word": [
            ("Al sergente ho parlato bene di te.", "I spoke well of you to the sergeant."),
            ("Il sergente sa cos'hai fatto. Gliel'ho detto io.", "The sergeant knows what you did. I told him."),
        ],
        "c_suit": [
            ("Fa' un po' tu.", "Please yourself."),
            ("Va bene. Se cambi idea, è qui.", "All right. If you change your mind, it's here."),
        ],
        "c_owe": [
            ("Sono in debito con te.", "I'm in your debt."),
            ("Questa te la ricordo. Grazie.", "I'll remember this one. Thanks."),
        ],
        "c_report": [
            ("Ho il rapporto.", "I have the report."),
            ("Novità dalla squadra.", "News from the section."),
        ],
        "c_request": [
            ("Permette una domanda?", "May I ask a question?"),
            ("Avrei una cosa da chiedere.", "I've something to ask."),
        ],
        "c_wont": [
            ("{name} non ce la fa più. Non si alza.", "{name} can't go on. {He|She} won't get up."),
            ("{name} si è {piantato|piantata} lì. Niente da fare.", "{name}'s rooted there. Nothing doing."),
        ],
        "c_newman": [
            ("{Il nuovo|La nuova} non sta in piedi dalla paura.", "The new {man|girl} can't stand for fright."),
            ("{Quello nuovo trema tutto. Va guardato|Quella nuova trema tutta. Va guardata}.", "The new one's shaking all over. Needs watching."),
        ],
        "c_sentries": [
            ("Le sentinelle sono fuori. Tutto a posto.", "The sentries are out. All in order."),
            ("Vedette piazzate. Ho fatto io il giro.", "Lookouts placed. I made the rounds."),
        ],
        "c_advise": [
            ("Se permette, signor tenente -", "If I may, sir -"),
            ("Un suggerimento, se vuole sentirlo.", "A suggestion, if you'll hear it."),
            ("Con rispetto, signor tenente - una parola.", "With respect, sir - a word."),
        ],
        "c_done_it": [
            ("Era da fare. È fatto.", "It wanted doing. It's done."),
            ("Me ne sono <occupato|occupata> io.", "I've seen to it myself."),
        ],
        "c_runner": [
            ("Portaordini. Comandi.", "Runner. At your orders."),
            ("Sono il portaordini. A chi lo porto?", "I'm the runner. Who do I take it to?"),
        ],
        "c_orderly": [
            ("C'è il brodo caldo. Lo prenda.", "There's hot broth. Take it."),
            ("Mangi qualcosa, finché è caldo.", "Eat something, while it's hot."),
        ],
        "c_signals": [
            ("C'è un fonogramma per lei.", "There's a signal for you."),
            ("La chiamano dal battaglione.", "Battalion's calling for you."),
        ],
        "c_stripes_proud": [
            ("Sergente! Finalmente uno giusto.", "Sergeant! The right man at last."),
            ("Bei galloni. Te li dovevano da un pezzo.", "Fine stripes. They've owed you them a long time."),
        ],
        "c_stripes_cool": [
            ("Ah, sergente. Adesso ci guardi dall'alto.", "Ah, sergeant. Now you look down on us."),
            ("I galloni. Vediamo se cambi.", "The stripes. We'll see if you change."),
        ],
        "c_commission": [
            ("Signor tenente. Suona strano, detto a te.", "Lieutenant, sir. Sounds strange, said to you."),
            ("Ufficiale! E chi l'avrebbe detto.", "An officer! Who'd have thought it."),
        ],
        "c_checks": [
            ("I tuoi come stanno?", "How are your lot?"),
            ("Dalla tua squadra, problemi?", "Any trouble from your section?"),
        ],
        # ------------------------------------------------------------ needs
        "n_ask_food": [
            ("Hai qualcosa da mangiare?", "Have you anything to eat?"),
            ("Ti avanza una galletta?", "Have you a biscuit to spare?"),
            ("Un boccone, per carità. Sono vuoto.", "A mouthful, for pity's sake. I'm empty."),
        ],
        "n_ask_water": [
            ("Mi dai un sorso d'acqua?", "Will you give me a sip of water?"),
            ("Hai acqua? La mia è finita.", "Have you water? Mine's finished."),
            ("Ho la gola secca. Un goccio?", "My throat's dry. A drop?"),
        ],
        "n_share": [
            ("Prendi il mio rancio. Tu ne hai più bisogno.", "Take my ration. You need it more."),
            ("Mangia la mia parte. Io sto bene.", "Eat my share. I'm all right."),
            ("Tieni. Io ho già mangiato.", "Here. I've eaten already."),
        ],
        "n_sleep": [
            ("Tu dormi in piedi. Buttati giù.", "You're asleep on your feet. Lie down."),
            ("Va' a dormire. È un ordine.", "Go and sleep. That's an order."),
            ("Chiudi gli occhi un'ora. Ti sveglio io.", "Close your eyes for an hour. I'll wake you."),
        ],
    },
    # ====================================================================================== French
    "fr": {
        # ------------------------------------------------------------ a leader, and what his men make of him
        "lead_frontal": [
            ("Debout! Droit dessus! Suivez-moi!", "Up! Straight at them! Follow me!"),
            ("Tant pis pour la mitrailleuse - en avant!", "Never mind the gun - forward!"),
            ("Tout le monde debout! On y entre!", "On your feet! We're going in!"),
        ],
        "lead_freeze": [
            ("Couchés! Restez... restez couchés!", "Stay down! Just - stay down!"),
            ("Attendez. On attend les ordres.", "Wait. We wait for orders."),
            ("Que personne ne bouge!", "Nobody move!"),
        ],
        "lead_bolt": [
            ("En arrière! Tout le monde en arrière!", "Back! Everybody back!"),
            ("On peut pas rester là - filez!", "We can't stay here - get out!"),
            ("Repliez-vous! Repliez-vous, vite!", "Pull back! Pull back, quick!"),
        ],
        "lead_bunch": [
            ("Serrez! Serrez sur moi!", "Close up! Close up on me!"),
            ("Restez groupés! Près de moi!", "Keep together! Near me!"),
            ("Vous écartez pas - restez avec moi!", "Don't spread out - stay with me!"),
        ],
        "men_doubt": [
            ("{Il|Elle} va tous nous faire tuer.", "{He|She}'ll get us all killed."),
            ("Qui lui a donné un groupe, à {celui-là|celle-là}?", "Who gave that one a section?"),
            ("Encore un coup pareil et je me lève plus.", "Another like that and I'm not getting up."),
        ],
        "men_trust": [
            ("{Il|Elle} connaît son affaire.", "{He|She} knows {his|her} business."),
            ("Collez à {lui. Il|elle. Elle} nous sortira de là.", "Stick with {him|her}. {He|She}'ll see us through."),
            ("Je te l'avais dit, {qu'il|qu'elle} nous ferait contourner.", "Told you {he|she}'d get us round it."),
        ],
        "o_halfhearted": [
            ("On essaiera. S'il le faut.", "We'll try it. If we must."),
            ("Bien, mon lieutenant. ...Tout de suite, c'est tout de suite?",
             "Yes, sir. ...When you say now, you mean now?"),
            ("On ira. N'en attendez pas trop.", "We'll go. Don't expect much."),
        ],
        "about_leader_fine": [
            ("{n}? {Le meilleur|La meilleure}. Si quelqu'un nous sort de là, c'est {lui|elle}.",
             "{n}? Best there is. If anybody gets us out of this, {he|she} will."),
            ("{n}, je {le|la} suivrais partout. {Il|Elle} nous gaspille pas.",
             "I'd follow {n} anywhere. {He|She} doesn't spend us for nothing."),
            ("{n} mange {le dernier et sort le premier|la dernière et sort la première}. Ça dit tout.",
             "{n} eats last and goes out first. That says it all."),
        ],
        "about_leader_ok": [
            ("{n}, ça va. {Il|Elle} connaît le métier. Pas de risques pour rien.",
             "{n}'s all right. Knows {his|her} job. Doesn't take chances {he|she} doesn't have to."),
            ("{n}? {Il|Elle} fera l'affaire. J'ai connu pire.", "{n}? {He|She}'ll do. I've had worse."),
            ("{n}, c'est pas un aigle. Mais {il|elle} vous ramène.", "{n}'s no eagle. But {he|she} brings you back."),
        ],
        "about_leader_bad": [
            ("{n} va tous nous faire tuer. Garde ça pour toi.",
             "{n}'s going to get us all killed. Keep that to yourself."),
            ("Demande à ceux {qu'il|qu'elle} a déjà perdus ce qu'ils pensent de {n}.",
             "Ask the ones {he|she}'s already lost what they think of {n}."),
            ("Avec {n} devant, je repère toujours par où filer.",
             "With {n} in front, I always mark the way out."),
        ],
        "about_leader_overpromoted": [
            ("{n} était un bon caporal. Fallait {le|la} laisser caporal.",
             "{n} was a good corporal. They should have left {him|her} one."),
            ("{n} regarde la carte comme si c'était du chinois.",
             "{n} looks at the map as if it were in Chinese."),
            ("{n}, avec quatre hommes, ça allait. Avec douze, {il est perdu|elle est perdue}.",
             "{n} was fine with four men. With twelve {he|she}'s lost."),
        ],
        "about_leader_appointee": [
            ("{n} connaît quelqu'un à la division. C'est comme ça {qu'il|qu'elle} nous a eus.",
             "{n} knows somebody at division. That's how {he|she} got us."),
            ("{n} avait un bureau il y a un mois. Ça se voit.",
             "{n} had a desk a month ago. You can tell."),
            ("{n} a du piston. Le reste, {il|elle} l'a pas appris.",
             "{n} has friends in high places. The rest {he|she} never learned."),
        ],
        "about_leader_coward": [
            ("T'as remarqué? {n} est jamais là où ça tire.",
             "You notice {n} is never where the firing is?"),
            ("Au premier obus, {n} est {le premier couché et le dernier|la première couchée et la dernière} debout.",
             "First round over, {n} is the first one down and the last one up."),
            ("{n} commande très bien. Du fond de son trou.",
             "{n} commands very well. From the bottom of {his|her} hole."),
        ],
        "about_leader_drunk": [
            ("Sens son haleine avant de suivre {n}.",
             "Smell {his|her} breath before you follow {n}."),
            ("Dans le bidon de {n}, c'est pas de l'eau. Tout le monde le sait.",
             "{n}'s canteen isn't water. Everybody knows it."),
            ("{n} tremble le matin. C'est la gnôle, pas la peur.",
             "{n} shakes in the morning. It's the brandy, not fear."),
        ],
        "about_leader_martinet": [
            ("{n} nous a fait astiquer les boutons la veille de l'attaque.",
             "{n} had us polishing buttons the night before the attack."),
            ("Avec {n}, c'est le règlement, quoi que dise le terrain.",
             "With {n} it's the regulations, whatever the ground says."),
            ("{n} nous mènera sur la mitrailleuse au pas cadencé.",
             "{n} will march us onto the gun in step."),
        ],
        "about_leader_glory": [
            ("{n} veut sa médaille. C'est nous qui la payons.",
             "{n} wants a medal. We're how {he|she} gets it."),
            ("{n} nous porte volontaires pour tout. C'est pas {lui|elle} qui passe devant.",
             "{n} volunteers us for everything. {He|She}'s not the one who goes first."),
            ("{n} rêve d'une citation. À son nom, pas aux nôtres.",
             "{n} dreams of a citation. In {his|her} name, not ours."),
        ],
        "about_leader_cynic": [
            ("Ils se valent tous. {Lui|Elle} obéit, et nous on crève.",
             "They're all the same. {He|She}'ll do as {he|she}'s told and we'll do the dying."),
            ("{n} ou un autre, qu'est-ce que ça change? Le trou est le même.",
             "{n} or another, what's the difference? The hole's the same."),
            ("Un sergent en vaut un autre. Pas la soupe.",
             "One sergeant's as good as another. Not so the soup."),
        ],
        "repute_natural": [
            ("On dit que c'est {le meilleur tireur|la meilleure tireuse} de la compagnie. Et {il|elle} se tait.",
             "They say {he|she}'s the best shot in the company, and {he|she} never says a word about it."),
            ("Le groupe raconte déjà des histoires sur {lui|elle}. Presque toutes vraies.",
             "The section tells stories about {him|her} already. Most of them are true."),
            ("Soldat de naissance, qu'ils disent. Et {il|elle} s'en vante pas.",
             "A born soldier, they say. And {he|she} doesn't boast of it."),
        ],
        "repute_dud": [
            ("Le groupe {le|la} met là où {il|elle} peut pas faire de mal.",
             "The section keeps {him|her} where {he|she} can't hurt anybody."),
            ("Paraît {qu'il|qu'elle} a fermé les yeux à son premier coup. {Il|Elle} les a pas rouverts.",
             "They say {he|she} closed {his|her} eyes the first time {he|she} fired, and hasn't opened them since."),
            ("Quand ça tire, les autres font sa part en plus.",
             "When the shooting starts, the others do {his|her} share as well."),
        ],
        "repute_leader": [
            ("Ses hommes {le|la} suivraient jusque dans la mer.", "{His|Her} men would follow {him|her} into the sea."),
            ("On dit que son groupe a perdu moins de monde que tous les autres.",
             "They say {his|her} section has lost fewer men than any other."),
            ("Quand {il|elle} parle, même les anciens se taisent.",
             "When {he|she} speaks, even the old hands are quiet."),
        ],
        "repute_hopeless": [
            ("Ses hommes lui font pas confiance. Ça se voit: ils se lèvent lentement.",
             "{His|Her} own men don't trust {him|her}. You can see it in how slowly they get up."),
            ("Le groupe lui a trouvé un nom. Pas devant {lui|elle}.",
             "The section has a name for {him|her}. Not to {his|her} face."),
            ("Paraît que ses hommes demandent tous leur mutation.",
             "They say {his|her} men are all asking for a transfer."),
        ],
        "repute_killer": [
            ("{Il|Elle} en a plus à son compte que personne ici. On lui demande rien.",
             "{He|She} has more of them to {his|her} name than anyone here. Nobody asks {him|her} about it."),
            ("On dit {qu'il|qu'elle} compte plus. Et {qu'il|qu'elle} dort bien.",
             "They say {he|she}'s stopped counting. And sleeps well."),
            ("Autour {de lui|d'elle}, on parle bas. On sait ce {qu'il|qu'elle} a fait.",
             "Men speak low around {him|her}. They know what {he|she}'s done."),
        ],
        # ------------------------------------------------------------ a tank's crew, down the intercom
        "v_stall": [
            ("Il a calé! Je relance.", "She's stalled! Starting her again."),
            ("Moteur calé! Je redémarre!", "Engine's stalled! Restarting!"),
        ],
        "v_gun_runback": [
            ("Il a reculé et il revient pas - le canon est fichu!",
             "She's run back and stayed back - the gun's finished!"),
            ("Le tube est resté en arrière! Pièce hors service!", "The barrel's stayed back! Gun's out of action!"),
        ],
        "v_track_out_l": [
            ("Chenille gauche partie! On bouge plus!", "Track's gone, left side! We're not going anywhere!"),
            ("On a perdu la chenille gauche!", "We've lost the left track!"),
        ],
        "v_track_out_r": [
            ("Chenille droite partie! On bouge plus!", "Track's gone, right side! We're not going anywhere!"),
            ("On a perdu la chenille droite!", "We've lost the right track!"),
        ],
        "v_track_out": [
            ("Chenille partie! On bouge plus!", "Track's gone! We're not going anywhere!"),
            ("On est déchenillés! Cloués ici!", "We've thrown a track! Stuck here!"),
        ],
        "v_track_hit": [
            ("Le train de roulement est touché - ça traîne!", "Running gear's hit - she's dragging!"),
            ("La chenille claque! Il tire d'un côté!", "The track's flapping! She's pulling to one side!"),
        ],
        "v_engine_out": [
            ("Le moteur est mort!", "Engine's gone!"),
            ("Plus de moteur!", "No engine!"),
        ],
        "v_engine_hit": [
            ("Moteur touché - il tourne mal!", "Engine's hit - she's running rough!"),
            ("Le moteur a des ratés!", "The engine's missing!"),
        ],
        "v_trans_out": [
            ("Transmission cassée - il avance plus!", "Transmission's smashed - she won't move!"),
            ("La boîte est en miettes! On est arrêtés!", "Gearbox is in pieces! We're stopped!"),
        ],
        "v_trans_hit": [
            ("La boîte est coincée en première!", "Gearbox is jammed in low!"),
            ("Les vitesses passent plus!", "She won't take a gear!"),
        ],
        "v_rad_out": [
            ("Radiateur crevé - si on roule, il bout!", "Radiator's holed - she'll boil if we drive her!"),
            ("Le radiateur est une passoire!", "The radiator's a sieve!"),
        ],
        "v_rad_hit": [
            ("On perd de l'eau!", "We're losing water!"),
            ("Le radiateur fuit!", "The radiator's leaking!"),
        ],
        "v_gun_out": [
            ("Le canon est hors de combat!", "The gun's knocked out!"),
            ("La pièce tire plus!", "The gun won't fire!"),
        ],
        "v_gun_hit": [
            ("Canon abîmé - le recul est faussé!", "Gun's damaged - the recoil's all wrong!"),
            ("Le canon a pris un coup!", "The gun's taken a knock!"),
        ],
        "v_turret_out": [
            ("La tourelle est bloquée!", "Turret's jammed!"),
            ("La tourelle tourne plus!", "The turret won't turn!"),
        ],
        "v_turret_hit": [
            ("La couronne accroche - je tourne à la main!", "Ring's fouled - cranking by hand!"),
            ("La tourelle racle! Je passe à la manivelle!", "The turret's grinding! I'm on the handle!"),
        ],
        "v_traverse": [
            ("Plus de pointage - je tourne à la main!", "Traverse is dead - cranking by hand!"),
            ("Le moteur de tourelle est mort! À la manivelle!", "The turret motor's dead! On the handle!"),
        ],
        "v_sight_out": [
            ("La lunette est en miettes - je vise par le tube!", "Sight's smashed - I'm laying over the barrel!"),
            ("J'ai plus de lunette de tir!", "I've lost my gun sight!"),
        ],
        "v_sight_hit": [
            ("La lunette est fêlée!", "Sight's cracked!"),
            ("Je vois double dans la lunette!", "The sight's showing double!"),
        ],
        "v_optics_out": [
            ("Les épiscopes sont partis - j'y vois rien!", "Periscopes are gone - I'm blind in here!"),
            ("Je vois plus dehors!", "I can't see out!"),
        ],
        "v_optics_hit": [
            ("L'épiscope est fêlé!", "Periscope's cracked!"),
            ("Ils m'ont cassé une glace!", "They've broken one of my glasses!"),
        ],
        "v_radio_out": [
            ("La radio est morte!", "Radio's dead!"),
            ("Le poste répond plus!", "The set's gone silent!"),
        ],
        "v_radio_hit": [
            ("L'antenne est partie!", "The aerial's gone!"),
            ("Ils nous ont fauché l'antenne!", "They've shot away the aerial!"),
        ],
        "v_fuel": [
            ("Réservoir crevé - ça sent l'essence!", "Fuel tank's holed - I can smell petrol!"),
            ("On perd du carburant!", "We're losing fuel!"),
        ],
        "v_ammo": [
            ("Touché aux casiers à obus!", "Hit in the racks!"),
            ("Ils ont tapé dans les obus!", "They've hit the rounds!"),
        ],
        "v_mg_out": [
            ("La mitrailleuse est hors service!", "Machine gun's out!"),
            ("La mitrailleuse de bord tire plus!", "The hull gun won't fire!"),
        ],
        "v_burning": [
            ("On flambe! Sortez! Sortez!", "We're burning! Get out! Get out!"),
            ("Le feu partout! Tout le monde dehors!", "Fire everywhere! Everybody out!"),
        ],
        "v_fire_engine": [
            ("Le feu au moteur!", "Fire in the engine!"),
            ("Ça brûle dans le compartiment moteur!", "The engine bay's burning!"),
        ],
        "v_fire_fuel": [
            ("Le carburant a pris feu!", "Fuel's alight!"),
            ("L'essence flambe!", "The petrol's burning!"),
        ],
        "v_fire_racks": [
            ("Les casiers fument!", "The racks are smouldering!"),
            ("Ça fume du côté des obus!", "There's smoke coming off the rounds!"),
        ],
        "v_fire_deck": [
            ("Ça brûle sur la plage arrière!", "We're alight on the back deck!"),
            ("Des flammes sur le capot moteur!", "Flames on the engine cover!"),
        ],
        "v_fire": [
            ("Au feu!", "Fire!"),
            ("Le feu à bord!", "Fire aboard!"),
        ],
        "v_fire_out": [
            ("Le feu est éteint!", "Fire's out!"),
            ("Éteint! C'est éteint!", "Out! It's out!"),
        ],
        "v_hatch_hull": [
            ("Mon volet est coincé!", "My hatch is jammed!"),
            ("Ma trappe s'ouvre pas!", "My hatch won't open!"),
        ],
        "v_hatch_turret": [
            ("La trappe de tourelle veut pas bouger!", "The turret hatch won't shift!"),
            ("Le tourelleau est coincé!", "The cupola's stuck!"),
        ],
        "v_fuel_gone": [
            ("C'était la dernière goutte - tout a coulé.", "That's the last of the fuel - it's all run out of her."),
            ("Réservoirs à sec. Plus rien.", "Tanks are dry. Nothing left."),
        ],
        "v_seized": [
            ("Il a serré. Le moteur est fini.", "She's seized solid. That's the engine."),
            ("Moteur grippé. Rien à faire.", "Engine's seized. Nothing to be done."),
        ],
        "v_boiling": [
            ("Il bout - le moteur perd sa puissance!", "She's boiling - the engine's losing power!"),
            ("L'eau bout! Il tire plus!", "The water's boiling! She's got no pull!"),
        ],
        "tank_bail": [
            ("Abandonnez le char!", "Abandon the tank!"),
            ("Équipage, dehors! Vite!", "Crew, out! Quick!"),
        ],
        "tank_fire": [
            ("Le feu! Tout le monde hors du char!", "Fire! Everybody out of the tank!"),
            ("Ça flambe - sautez!", "She's all alight - jump for it!"),
        ],
        # ------------------------------------------------------------ a landing from the sea
        "land_coxswain": [
            ("Hors de mon bateau! Je repars chercher la vague suivante.",
             "Off my boat! I'm going back for the next wave."),
            ("Débarquez! Je reste pas ici!", "Get ashore! I'm not staying here!"),
        ],
        "land_beachmaster": [
            ("Dégagez la plage! À la sortie - remuez-vous!", "Get off the beach! Up to the exit - move!"),
            ("Restez pas sur le sable! Avancez!", "Don't stop on the sand! Keep going!"),
        ],
        "land_no_fire": [
            ("Négatif. C'est au milieu des nôtres. Je ne tire pas.",
             "Negative. That is inside our own troops. Will not fire."),
            ("Négatif. Trop près de nos troupes.", "Negative. Too close to our own troops."),
        ],
        "land_lookout": [
            ("{n} barges en ligne, elles arrivent sur {where}!", "{n} boats in line, coming in on {where}!"),
            ("J'en compte {n}! Elles piquent sur {where}!", "I count {n}! Heading for {where}!"),
        ],
        # ------------------------------------------------------------ comrades
        "c_warn": [
            ("Gare à toi! {dir}!", "Watch yourself! {dir}!"),
            ("Fais gaffe! Y en a un {dir}!", "Look out! One of them {dir}!"),
        ],
        "c_warn_sniper": [
            ("Couche-toi! Un tireur {dir}!", "Down! A sniper {dir}!"),
            ("Y a un tireur isolé {dir}! Te lève pas!", "There's a sniper {dir}! Don't get up!"),
        ],
        "c_warn_mg": [
            ("Mitrailleuse {dir}! Elle te tient!", "Machine gun {dir}! It's got you covered!"),
            ("Pas par là! Mitrailleuse {dir}!", "Not that way! Machine gun {dir}!"),
        ],
        "c_warn_tank": [
            ("Char {dir}! Il t'a vu!", "Tank {dir}! He's seen you!"),
            ("Tire-toi de là! Un char {dir}!", "Get away from there! A tank {dir}!"),
        ],
        "c_go": [
            ("Fonce! Je leur fais baisser la tête!", "Move! I'll keep their heads down!"),
            ("Maintenant! Vas-y, vas-y!", "Now! Go, go!"),
        ],
        "c_arc": [
            ("Recharge tranquille. Je guette devant.", "Load steady. I'm watching the front."),
            ("Ton côté, je m'en charge. Recharge!", "Your side's mine. Reload!"),
        ],
        "c_mag": [
            ("Des cartouches! Attrape!", "Cartridges! Catch!"),
            ("Tiens, des munitions! Je te les lance!", "Here, ammunition! Throwing it over!"),
        ],
        "c_drag": [
            ("Allez, je te tire de là!", "Come on, I'm pulling you out!"),
            ("Cramponne-toi! On va à couvert!", "Hang on! We're going under cover!"),
        ],
        "c_stay": [
            ("Je te lâche pas. Je suis là.", "I won't let go of you. I'm here."),
            ("Bouge pas. Je reste jusqu'à ce qu'ils viennent.", "Still. I'm staying till they come."),
        ],
        "c_smoke": [
            ("Y a la fumée! Filez maintenant!", "The smoke's up! Go now!"),
            ("Fumigène! Revenez!", "Smoke! Get back!"),
        ],
        "c_pair": [
            ("Je viens avec toi!", "I'm coming with you!"),
            ("Je te suis!", "I'm right behind you!"),
        ],
        "c_gun": [
            ("Je prends le F.M.!", "I'll take the light machine gun!"),
            ("La pièce est à moi! Des munitions!", "The gun's mine! Ammunition!"),
        ],
        "c_rally": [
            ("{Il avance tout seul|Elle avance toute seule}! Debout, tous!", "{He|She}'s going on alone! Up, all of you!"),
            ("{Le laissez pas seul|La laissez pas seule}! En avant!", "Don't leave {him|her} alone! Forward!"),
        ],
        "c_grudge": [
            ("Tiens. Prends et tais-toi.", "There. Take it and be quiet."),
            ("Oui, oui. Te voilà servi.", "Yes, yes. There you are."),
        ],
        "c_shirk": [
            ("{Lui|Elle}, je lui donne rien.", "I'm giving {him|her} nothing."),
            ("Qu'un autre s'en occupe, de {celui-là|celle-là}.", "Let somebody else see to that one."),
        ],
        "c_food": [
            ("J'ai un biscuit en trop. Prends.", "I've a spare biscuit. Take it."),
            ("Mange, va. On fait moitié-moitié.", "Eat, go on. We'll go halves."),
        ],
        "c_water": [
            ("Tiens, le bidon. Doucement, hein.", "Here's the canteen. Slowly, mind."),
            ("T'as soif? Il me reste une gorgée.", "Thirsty? I've a mouthful left."),
        ],
        "c_wound": [
            ("Ce pansement est à refaire. Viens voir.", "That dressing needs doing again. Come here."),
            ("Montre ta blessure. Bouge pas.", "Show me the wound. Still."),
        ],
        "c_dig": [
            ("Repose-toi. Je creuse à ta place.", "Rest. I'll dig in your place."),
            ("Donne la pelle, t'as les mains en sang.", "Give me the shovel, your hands are raw."),
        ],
        "c_stag": [
            ("Je veille. Ferme les yeux.", "I'll keep watch. Close your eyes."),
            ("Je prends la première garde. Dors.", "I'll stand the first guard. Sleep."),
        ],
        "c_wake": [
            ("Hé. Debout. C'est à toi.", "Hey. Up. Your turn."),
            ("Allez, c'est ton tour. Rien de neuf.", "Come on, it's your turn. Nothing new."),
        ],
        "c_tip": [
            ("Le fusil se nettoie avant de dormir.", "Clean your rifle before you sleep."),
            ("Bois pas tout d'un coup. Jamais.", "Don't drink it all at once. Ever."),
        ],
        "c_story": [
            ("{Il est retourné le chercher. Tout seul|Elle est retournée le chercher. Toute seule}.", "{He|She} went back to fetch him. Alone."),
            ("Tu sais ce {qu'il a fait, celui-là|qu'elle a fait, celle-là}?", "Do you know what that one did?"),
        ],
        "c_story_nick": [
            ("Tout le monde l'appelle {nick}, à présent.", "Everybody calls {him|her} {nick} by now."),
            ("{Lui|Elle}, c'est {nick}. T'as dû en entendre parler.", "That's {nick}. You'll have heard of {him|her}."),
        ],
        "c_shame": [
            ("{Il|Elle} nous a plantés là et {il|elle} a disparu.", "{He|She} left us there and vanished."),
            ("{Il|Elle} a pris ses jambes à son cou. On l'a tous vu.", "{He|She} took to {his|her} heels. We all saw it."),
        ],
        "c_word": [
            ("J'ai parlé de toi en bien au sergent.", "I spoke well of you to the sergeant."),
            ("Le sergent sait ce que t'as fait. Je lui ai dit.", "The sergeant knows what you did. I told him."),
        ],
        "c_suit": [
            ("Fais comme tu veux.", "Please yourself."),
            ("Bon. Si tu changes d'avis, c'est là.", "All right. If you change your mind, it's here."),
        ],
        "c_owe": [
            ("Je te dois une fière chandelle.", "I owe you a great deal."),
            ("Celle-là, je m'en souviendrai. Merci.", "I'll remember this one. Thanks."),
        ],
        "c_report": [
            ("J'ai le compte rendu.", "I have the report."),
            ("Des nouvelles du groupe.", "News from the section."),
        ],
        "c_request": [
            ("Vous permettez une question?", "May I ask a question?"),
            ("J'aurais quelque chose à demander.", "I've something to ask."),
        ],
        "c_wont": [
            ("{name} n'en peut plus. {Il|Elle} se lève pas.", "{name} can't go on. {He|She} won't get up."),
            ("{name} est {planté|plantée} là. Rien à faire.", "{name}'s rooted there. Nothing doing."),
        ],
        "c_newman": [
            ("{Le nouveau|La nouvelle} tient plus debout, de peur.", "The new {man|girl} can't stand for fright."),
            ("{Le bleu|La bleue} tremble de partout. Faut {le|la} surveiller.", "The recruit's shaking all over. Needs watching."),
        ],
        "c_sentries": [
            ("Les sentinelles sont dehors. Tout est en ordre.", "The sentries are out. All in order."),
            ("Guetteurs placés. J'ai fait la ronde.", "Lookouts placed. I made the rounds."),
        ],
        "c_advise": [
            ("Mon lieutenant, si je peux me permettre -", "If I may, sir -"),
            ("Une suggestion, si vous voulez l'entendre.", "A suggestion, if you'll hear it."),
            ("Sauf votre respect, mon lieutenant - un mot.", "With respect, sir - a word."),
        ],
        "c_done_it": [
            ("C'était à faire. C'est réglé.", "It wanted doing. It's settled."),
            ("Je m'en suis <occupé|occupée> moi-même.", "I've seen to it myself."),
        ],
        "c_runner": [
            ("Agent de liaison. À vos ordres.", "Runner. At your orders."),
            ("C'est moi le coureur. Je le porte à qui?", "I'm the runner. Who do I take it to?"),
        ],
        "c_orderly": [
            ("Y a de la soupe chaude. Prenez.", "There's hot soup. Take it."),
            ("Mangez un peu, tant que c'est chaud.", "Eat a little, while it's hot."),
        ],
        "c_signals": [
            ("Il y a un message radio pour vous.", "There's a signal for you."),
            ("Le bataillon vous demande.", "Battalion's asking for you."),
        ],
        "c_stripes_proud": [
            ("Sergent! Enfin un bon.", "Sergeant! A good one at last."),
            ("Beaux galons. Ils te les devaient depuis longtemps.",
             "Fine stripes. They've owed you them a long time."),
        ],
        "c_stripes_cool": [
            ("Tiens, sergent. Tu nous regardes de haut, maintenant.", "Well, sergeant. You look down on us now."),
            ("Les galons. On verra si tu changes.", "The stripes. We'll see if you change."),
        ],
        "c_commission": [
            ("Mon lieutenant. Ça sonne drôle, pour toi.", "Lieutenant, sir. Sounds odd, said to you."),
            ("Officier! Qui l'aurait cru.", "An officer! Who'd have thought it."),
        ],
        "c_checks": [
            ("Et les tiens, ça tient?", "And your lot, are they holding?"),
            ("Dans ton groupe, des ennuis?", "Any trouble in your section?"),
        ],
        # ------------------------------------------------------------ needs
        "n_ask_food": [
            ("T'as quelque chose à manger?", "Have you anything to eat?"),
            ("Il te reste un biscuit?", "Have you a biscuit left?"),
            ("Un morceau, par pitié. J'ai le ventre creux.", "A bite, for pity's sake. My belly's hollow."),
        ],
        "n_ask_water": [
            ("Tu me passes une gorgée d'eau?", "Will you give me a sip of water?"),
            ("T'as de l'eau? Mon bidon est vide.", "Have you water? My canteen's empty."),
            ("J'ai la gorge sèche. Une goutte?", "My throat's dry. A drop?"),
        ],
        "n_share": [
            ("Prends ma ration. T'en as plus besoin que moi.", "Take my ration. You need it more than I do."),
            ("Mange ma part. Moi, ça va.", "Eat my share. I'm all right."),
            ("Tiens. J'ai déjà mangé.", "Here. I've eaten already."),
        ],
        "n_sleep": [
            ("Tu dors debout. Allonge-toi.", "You're asleep on your feet. Lie down."),
            ("Va dormir. C'est un ordre.", "Go and sleep. That's an order."),
            ("Ferme les yeux une heure. Je te réveille.", "Close your eyes for an hour. I'll wake you."),
        ],
    },
}
