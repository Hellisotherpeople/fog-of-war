"""The later systems, for the Japanese and the Chinese soldier: a section leader who blunders and what his men
mutter about him, a tank's crew down the voice tube as she is hit, a landing from the sea, more for comrades
to say to each other, and hunger, thirst and sleep.  Romaji and pinyin as elsewhere, each with its English;
the Chinese lines carry their characters for the synthesiser.
"""
from __future__ import annotations

LINES = {
    "ja": {
        # ------------------------------------------------------------ a leader, and what his men make of him
        "lead_frontal": [
            ("Tate! Massugu tsukkome! Tsuzuke!", "Up! Straight at them! Follow me!"),
            ("Kijū ni kamau na! Zenshin!", "Never mind the gun! Advance!"),
            ("Tate! Shōmen kara iku zo!", "On your feet! We go in from the front!"),
            ("Mawaru hima wa nai! Shōmen totsugeki!", "No time to go round! Frontal charge!"),
        ],
        "lead_freeze": [
            ("Fusete iro! Tada... fusete iro!", "Stay down! Just... stay down!"),
            ("Mate. Meirei o mate.", "Wait. Wait for orders."),
            ("Dare mo ugoku na!", "Nobody move!"),
            ("Ima wa... ima wa matsu n da!", "For now... for now we wait!"),
        ],
        "lead_bolt": [
            ("Sagare! Zen'in sagare!", "Back! Everybody back!"),
            ("Koko ni wa orarenai! Dero!", "We can't stay here! Get out!"),
            ("Hike! Hike!", "Pull back! Pull back!"),
            ("Dame da! Ushiro e hashire!", "It's no good! Run for the rear!"),
        ],
        "lead_bunch": [
            ("Atsumare! Ore no tokoro e atsumare!", "Close up! Close up on me!"),
            ("Hanareru na! Ore ni tsuke!", "Keep together! On me!"),
            ("Hirogaru na! Ore no soba ni iro!", "Don't spread out! Stay with me!"),
            ("Minna kotchi da! Katamare!", "All of you over here! Close in!"),
        ],
        "men_doubt": [
            ("Ano hito no sei de minna shinu zo.", "{He|She}'ll get us all killed."),
            ("Dare ga are ni buntai o makaseta.", "Who gave {him|her} a section?"),
            ("Mō ichido are o yattara, ore wa tatan.", "Once more like that and I'm not getting up."),
            ("Jibun de nani o shite iru ka wakatte inai.", "{He|She} doesn't know what {he|she}'s doing."),
            ("Are de hanchō ka. Inochi ga ikutsu atte mo taran.", "Call that a squad leader. We'd need nine lives."),
            ("Heitai o koma to shika omotte inai.", "We're only pieces on a board to {him|her}."),
        ],
        "men_trust": [
            ("Ano hito wa shigoto o shitte iru.", "{He|She} knows {his|her} business."),
            ("Hanchō ni tsuite ike. Ikite kaereru.", "Stick with the squad leader. {He|She}'ll get us home."),
            ("Itta darō. Mawarimichi o mitsukeru hito da.", "I told you. {He|She} finds the way round."),
            ("Hanchō wa muda ni hito o korosan.", "The squad leader doesn't waste men."),
            ("Ano hito no shita nara yareru.", "Under {him|her}, we can do it."),
        ],
        "o_halfhearted": [
            ("Yatte mimasu. Yamu o enai nara.", "We'll try it. If we must."),
            ("Hai. ...Ima to wa, ima sugu de arimasu ka.", "Yes, sir. ...When you say now, you mean now?"),
            ("Ikimasu. Kitai wa shinaide kudasai.", "We'll go. Don't expect much."),
            ("Meirei nara... yarimasu.", "If it's an order... we'll do it."),
            ("Hai. Dekiru dake no koto wa.", "Yes, sir. What we can."),
        ],
        "about_leader_fine": [
            ("{n} gunsō ka? Ano hito ijō wa inai. Dareka ga tsurete kaeru nara, ano hito da.",
             "Sergeant {n}? There's none better. If anyone gets us out of this, {he|she} will."),
            ("{n} gunsō nara doko e de mo tsuite iku. Muda ni wa tsukawan hito da.",
             "I'd follow Sergeant {n} anywhere. {He|She} doesn't spend us for nothing."),
            ("{n} gunsō no shita de yokatta. Hontō da.", "I'm glad to be under Sergeant {n}. I mean it."),
            ("{n} gunsō wa ichiban mae ni tatsu. Dakara minna tsuite iku.",
             "Sergeant {n} stands out in front. That's why we all follow."),
            ("{n} gunsō ga iru kagiri, kono buntai wa daijōbu da.", "As long as Sergeant {n}'s here, this section's all right."),
        ],
        "about_leader_ok": [
            ("{n} gunsō wa warukunai. Shigoto wa wakatte iru. Iranu kiken wa okasan.",
             "Sergeant {n}'s all right. Knows {his|her} job. Doesn't take chances {he|she} doesn't have to."),
            ("{n} gunsō ka? Mā ii hō da. Motto hidoi no mo ita.", "Sergeant {n}? {He|She}'ll do. I've had worse."),
            ("{n} gunsō wa futsū da. Futsū ga ichiban ii.", "Sergeant {n}'s ordinary. Ordinary is best."),
            ("{n} gunsō ni monku wa nai. Naguru no mo hodo-hodo da.", "No complaints about Sergeant {n}. Even {his|her} beatings are moderate."),
            ("{n} gunsō nara, mā ikite kaereru darō.", "With Sergeant {n}, well, we'll likely live."),
        ],
        "about_leader_bad": [
            ("{n} gunsō wa oretachi o minna korosu zo. Dare ni mo iu na.",
             "Sergeant {n}'s going to get us all killed. Keep that to yourself."),
            ("{n} gunsō ga mō nakushita yatsura ni kiite miro.", "Ask the ones Sergeant {n}'s already lost."),
            ("{n} gunsō no meirei o kiku tabi, hara ga hieru.", "Every order from Sergeant {n}, my belly goes cold."),
            ("{n} gunsō no shita de wa, nagaku wa ikiraren.", "Nobody lives long under Sergeant {n}."),
            ("{n} gunsō ka... Ore wa nani mo iwan. Sore ga kotae da.", "Sergeant {n}... I'll say nothing. That's your answer."),
        ],
        "about_leader_overpromoted": [
            ("{n} gunsō wa ii gochō datta. Sono mama ni shite okeba yokatta.",
             "Sergeant {n} was a good corporal. Somebody should have left {him|her} one."),
            ("{n} gunsō wa chizu o gaikoku no ji no yō ni miru.", "Sergeant {n} looks at the map like it's in a foreign language."),
            ("{n} gunsō wa hitori no heitai to shite wa rippa da. Buntai wa omosugiru.",
             "As one soldier Sergeant {n}'s a fine one. A section's too heavy for {him|her}."),
            ("{n} gunsō wa jū-nin o ugokasu no ni, mada ichi-nin no atama da.",
             "Sergeant {n}'s moving ten men with one man's head."),
        ],
        "about_leader_appointee": [
            ("{n} gunsō wa shidan ni shiriai ga iru. Sore de kita n da.", "Sergeant {n} knows somebody at division. That's how {he|she} got us."),
            ("{n} gunsō wa hito-tsuki mae made tsukue ni ita. Mireba wakaru.", "Sergeant {n} had a desk a month ago. You can tell."),
            ("{n} gunsō no te o miro. Jimu no te da.", "Look at Sergeant {n}'s hands. Clerk's hands."),
            ("{n} gunsō wa erai hito no oi da sō da. Sore dake da.", "Sergeant {n}'s some great man's {nephew|niece}, they say. That's all there is to {him|her}."),
        ],
        "about_leader_coward": [
            ("{n} gunsō wa tama no tobu tokoro ni inai. Ki ga tsuita ka?", "You notice Sergeant {n} is never where the firing is?"),
            ("Ippatsu kuru to, {n} gunsō ga ichiban ni fusete, saigo ni tatsu.",
             "First round that comes over, Sergeant {n} is the first one down and the last one up."),
            ("{n} gunsō no koe wa itsumo ushiro kara kikoeru.", "Sergeant {n}'s voice always comes from behind."),
            ("\"Susume\" to iu ga, {n} gunsō wa susuman.", "{He|She} says 'advance', but Sergeant {n} doesn't."),
        ],
        "about_leader_drunk": [
            ("{n} gunsō ni tsuite iku mae ni, iki o kaide miro.", "Smell {his|her} breath before you follow Sergeant {n} anywhere."),
            ("{n} gunsō no suitō wa mizu ja nai. Minna shitte iru.", "Sergeant {n}'s canteen isn't water. Everybody knows it."),
            ("{n} gunsō wa asa kara sake no nioi da.", "Sergeant {n} smells of sake from the morning."),
            ("{n} gunsō wa nomanai to te ga furueru.", "Sergeant {n}'s hands shake unless {he|she}'s had a drink."),
        ],
        "about_leader_martinet": [
            ("{n} gunsō wa kōgeki no zen'ya ni botan o migakaseta. Sōten dōri ni kijū e arukaseru zo.",
             "Sergeant {n} had us polishing buttons the night before the attack. {He|She}'ll march us onto a gun by the book."),
            ("{n} gunsō wa chikei ga dō de arō to, kyōren dōri da.", "With Sergeant {n} it's the drill, whatever the ground says."),
            ("{n} gunsō wa tama no shita de mo fukusō o naosaseru.", "Sergeant {n} has you straighten your uniform under fire."),
            ("{n} gunsō ni wa tenpan ga subete da. Teki wa tenpan o yoman.",
             "The manual is everything to Sergeant {n}. The enemy hasn't read it."),
        ],
        "about_leader_glory": [
            ("{n} gunsō wa kunshō ga hoshii. Oretachi ga sono dōgu da.", "Sergeant {n} wants a medal. We're how {he|she} gets it."),
            ("{n} gunsō wa nan de mo shigan suru. Saki ni iku no wa oretachi da.",
             "Sergeant {n} volunteers us for everything. We're the ones who go first."),
            ("{n} gunsō no tegara wa, oretachi no hone de dekite iru.", "Sergeant {n}'s honours are made of our bones."),
            ("{n} gunsō wa kinshi kunshō no yume o mite iru. Oretachi wa akumu da.",
             "Sergeant {n} dreams of the Golden Kite. We get the nightmare."),
        ],
        "about_leader_cynic": [
            ("Minna onaji da. Iwareta tōri ni yatte, shinu no wa oretachi da.",
             "They're all the same. {He|She}'ll do what they tell {him|her} and we'll do the dying."),
            ("{n} gunsō mo hoka no mo kawaran. Hoshi ga fueru to hito ga kawaru.",
             "Sergeant {n}'s no different from the rest. More stars, and the man changes."),
            ("Hanchō nante dare de mo onaji da. Tama wa erabanai.", "A squad leader's a squad leader. Bullets don't choose."),
            ("{n} gunsō ka. Ue ni wa hai, shita ni wa baka. Itsumo no koto da.",
             "Sergeant {n}. 'Yes' upward and 'fool' downward. The usual."),
            ("Ii hanchō wa hayaku shinu. Warui no wa nokoru.", "The good squad leaders die early. The bad ones last."),
        ],
        "repute_natural": [
            ("Chūtai ichi no shashu da sō da. Jibun de wa hitokoto mo iwan.",
             "They say {he|she}'s the best shot in the company, and {he|she} never says a word about it."),
            ("Buntai de wa mō {ano otoko|ano hito} no hanashi o shite iru. Hotondo hontō da.",
             "The section tells stories about {him|her} already. Most of them are true."),
            ("Umaretsuki no heitai da to minna iu.", "A born soldier, everyone says."),
            ("{Ano otoko|Ano hito} ga iru to, minna ochitsuku sō da.", "They say men steady when {he|she}'s about."),
        ],
        "repute_dud": [
            ("Buntai de wa, dare mo kizutsukenai tokoro ni oite iru sō da.",
             "The section keeps {him|her} where {he|she} can't hurt anybody."),
            ("Hajimete utta toki ni me o tsubutte, sore kiri akete inai to iu.",
             "They say {he|she} closed {his|her} eyes the first time {he|she} fired, and hasn't opened them since."),
            ("{Ano otoko|Ano hito} ni wa mizu-kumi shika saseran to iu.", "They say {he|she}'s only trusted to fetch water."),
            ("Tatakai ni naru to, itsumo doko ka ni kieru sō da.", "When the fighting starts {he|she}'s always somewhere else, they say."),
        ],
        "repute_leader": [
            ("Buka wa ano hito ni tsuite umi no naka made iku.", "{His|Her} men would follow {him|her} into the sea."),
            ("Daitai de ichiban shisha no sukunai buntai da sō da.",
             "They say {his|her} section has lost fewer men than any in the battalion."),
            ("Ano hito no buntai ni hairitagaru heitai ga ōi.", "Plenty of men want into {his|her} section."),
            ("Koe o aragenai no ni, minna ugoku. Sō iu hito da.", "{He|She} never raises {his|her} voice and they all move. That kind of {man|woman}."),
        ],
        "repute_hopeless": [
            ("Jibun no buka ni shin'yō sarete inai. Tachiagaru no ga osoi no de wakaru.",
             "{His|Her} own men don't trust {him|her}. You can see it in how slowly they get up."),
            ("Buntai de wa adana ga tsuite iru. Men to mukatte wa iwan.",
             "The section has a name for {him|her}. Not to {his|her} face."),
            ("Ano hito no buntai wa hojūhei bakari da. Wake wa wakaru na.",
             "{His|Her} section is all replacements. You can guess why."),
            ("Meirei o dasu to, buka ga kao o miawaseru sō da.", "When {he|she} gives an order, they say {his|her} men look at each other."),
        ],
        "repute_killer": [
            ("Koko no dare yori mo ōku taoshite iru. Dare mo kikanai.",
             "{He|She} has more of them to {his|her} name than anyone here. Nobody asks {him|her} about it."),
            ("Jūken de nan-nin mo yatta sō da. Hanashi wa shinai.", "Several with the bayonet, they say. {He|She} doesn't talk."),
            ("Ano me o miro. Kazu o kazoeru no o yameta me da.", "Look at {his|her} eyes. {He|She} stopped counting long ago."),
            ("Yoru hitori de dete, asa kaette kuru. Dare mo tazunenai.", "{He|She} goes out alone at night and is back by morning. Nobody asks."),
        ],
        # ------------------------------------------------------------ a tank's crew
        "v_stall": [
            ("Ensuto da! Kakenaosu!", "She's stalled! Starting her again."),
            ("Kikan ga tomatta! Shidō suru!", "Engine's stopped! Starting up!"),
            ("Tomatta! Mō ichido kakeru!", "She's stopped! Trying her again!"),
        ],
        "v_gun_runback": [
            ("Hōshin ga sagatta mama da! Hō wa dame da!", "She's run back and stayed back - the gun's finished!"),
            ("Chūtaiki ga modoran! Hō wa owari da!", "The recoil won't return! The gun's done!"),
            ("Hō ga fukuza shinai! Utenai!", "Gun won't run out! Can't fire!"),
        ],
        "v_track_out_l": [
            ("Hidari no ritai ga kireta! Ugokenai!", "Track's gone, left side! We're not going anywhere!"),
            ("Hidari ritai, setsudan! Kōdō funō!", "Left track cut! We can't move!"),
            ("Hidari no ritai ga hazureta! Mō ugokan!", "Left track's off! She won't budge!"),
        ],
        "v_track_out_r": [
            ("Migi no ritai ga kireta! Ugokenai!", "Track's gone, right side! We're not going anywhere!"),
            ("Migi ritai, setsudan! Kōdō funō!", "Right track cut! We can't move!"),
            ("Migi no ritai ga hazureta! Mō ugokan!", "Right track's off! She won't budge!"),
        ],
        "v_track_out": [
            ("Ritai ga kireta! Ugokenai!", "Track's gone! We're not going anywhere!"),
            ("Ritai o yarareta! Kōdō funō!", "They've got the track! We can't move!"),
            ("Ritai ga nai! Koko made da!", "No track! This is as far as she goes!"),
        ],
        "v_track_hit": [
            ("Ashimawari ni hidan! Hikizutte iru!", "Running gear's hit - she's dragging!"),
            ("Tenrin o yarareta! Katamuku zo!", "Road wheel's hit! She's pulling over!"),
            ("Ritai ga yurunda! Omoi zo!", "Track's gone slack! She's heavy!"),
        ],
        "v_engine_out": [
            ("Kikan ga yarareta!", "Engine's gone!"),
            ("Hatsudōki, teishi!", "Engine dead!"),
            ("Kikan ga shinda! Kakaran!", "Engine's dead! She won't start!"),
        ],
        "v_engine_hit": [
            ("Kikan ni hidan! Chōshi ga okashii!", "Engine's hit - she's running rough!"),
            ("Hatsudōki ga iki o tsuite iru!", "The engine's coughing!"),
            ("Kikan ni atatta! Kaiten ga ochiru!", "Hit in the engine! Revs are dropping!"),
        ],
        "v_trans_out": [
            ("Hensokuki ga kowareta! Ugokan!", "Transmission's smashed - she won't move!"),
            ("Hensokuki o yarareta! Hashirenai!", "Transmission's hit! She can't run!"),
            ("Giya ga kudaketa! Ugokenai!", "Gears are in pieces! We can't move!"),
        ],
        "v_trans_hit": [
            ("Teisoku kara nukenai!", "Gearbox is jammed in low!"),
            ("Giya ga kirikawaran!", "The gears won't change!"),
            ("Hensokuki ga kande iru! Teisoku no mama da!", "Gearbox is binding! Stuck in low!"),
        ],
        "v_rad_out": [
            ("Reikyakuki ni ana da! Hashiru to yakitsuku zo!", "Radiator's holed - she'll boil if we drive her!"),
            ("Reikyakuki o yarareta! Hashirasu na!", "Radiator's hit! Don't drive her!"),
            ("Reikyaku ga kikan! Kikan ga yakeru!", "No cooling! The engine will cook!"),
        ],
        "v_rad_hit": [
            ("Mizu ga morete iru!", "We're losing water!"),
            ("Reikyakusui ga hette iku!", "The coolant's going down!"),
            ("Mizu-more da! Ondo ga agaru!", "Water leak! Temperature's rising!"),
        ],
        "v_gun_out": [
            ("Hō o yarareta!", "The gun's knocked out!"),
            ("Shuhō, shiyō funō!", "Main gun out of action!"),
            ("Hō ga kowasareta! Utenai!", "Gun's wrecked! Can't fire!"),
        ],
        "v_gun_hit": [
            ("Hō ni hidan! Kōza ga okashii!", "Gun's damaged - the recoil's all wrong!"),
            ("Hō ga itande iru! Hendō ga hen da!", "Gun's hurt! She's kicking wrong!"),
            ("Hōshin ni atatta! Ki o tsukete ute!", "Barrel's been hit! Fire her carefully!"),
        ],
        "v_turret_out": [
            ("Hōtō ga ugokan!", "Turret's jammed!"),
            ("Hōtō, senkai funō!", "Turret won't traverse!"),
            ("Hōtō ga kande ugokanai!", "Turret's seized fast!"),
        ],
        "v_turret_hit": [
            ("Hōtō-wa ga kanda! Te de mawasu!", "Ring's fouled - cranking by hand!"),
            ("Hōtō ga omoi! Te-mawashi da!", "Turret's stiff! Hand crank!"),
            ("Senkai ga shibui! Te de yaru!", "Traverse is sticking! Doing it by hand!"),
        ],
        "v_traverse": [
            ("Senkai sōchi ga shinda! Te de mawasu!", "Traverse is dead - cranking by hand!"),
            ("Dōryoku senkai, dame! Te-mawashi!", "Power traverse gone! Hand crank!"),
            ("Senkai ga kikan! Handoru de mawasu!", "No traverse! Turning her on the handle!"),
        ],
        "v_sight_out": [
            ("Shōjunkyō ga wareta! Hōshin-goshi ni nerau!", "Sight's smashed - I'm laying over the barrel!"),
            ("Shōjunkyō o yarareta! Mekensan de utsu!", "Sight's gone! Firing by eye!"),
            ("Shōjun dekin! Hōshin de nerau!", "Can't lay! Aiming down the barrel!"),
        ],
        "v_sight_hit": [
            ("Shōjunkyō ni hibi da!", "Sight's cracked!"),
            ("Shōjunkyō ga kumotta!", "The sight's clouded!"),
            ("Shōjunkyō ga zureta!", "The sight's knocked out of line!"),
        ],
        "v_optics_out": [
            ("Tenbōkyō ga zenbu dame da! Nani mo mien!", "Periscopes are gone - I'm blind in here!"),
            ("Soto ga mienai! Tenbōkyō o yarareta!", "Can't see out! They've got the periscopes!"),
            ("Mekura da! Tenbōkyō ga nai!", "I'm blind! No periscopes!"),
        ],
        "v_optics_hit": [
            ("Tenbōkyō ni hibi da!", "Periscope's cracked!"),
            ("Tenbōkyō ga hitotsu wareta!", "One periscope's broken!"),
            ("Nozoki-ana ga yarareta! Miezurai!", "Vision slit's hit! Hard to see!"),
        ],
        "v_radio_out": [
            ("Musen ga shinda!", "Radio's dead!"),
            ("Musenki, kowareta!", "Wireless set's smashed!"),
            ("Musen ga tsūjin!", "Can't raise anyone on the set!"),
        ],
        "v_radio_hit": [
            ("Kūchūsen ga tonda!", "The aerial's gone!"),
            ("Antena o yarareta!", "They've shot the aerial off!"),
            ("Musen ga zatsuon bakari da!", "Nothing but static on the set!"),
        ],
        "v_fuel": [
            ("Nenryōsō ni ana da! Abura no nioi ga suru!", "Fuel tank's holed - I can smell fuel!"),
            ("Nenryō ga morete iru! Niou zo!", "Fuel's leaking! I can smell it!"),
            ("Nenryōsō o yarareta! Hi ni ki o tsukero!", "Fuel tank's hit! Mind any flame!"),
        ],
        "v_ammo": [
            ("Dan'yakuka ni hidan!", "Hit in the racks!"),
            ("Dan'yaku ni atatta!", "They've hit the ammunition!"),
            ("Tamaoki o yarareta!", "The ammunition stowage is hit!"),
        ],
        "v_mg_out": [
            ("Kijū ga dame da!", "Machine gun's out!"),
            ("Shasai kijū, shiyō funō!", "Hull gun out of action!"),
            ("Kijū o yarareta! Utenai!", "The machine gun's hit! Can't fire it!"),
        ],
        "v_burning": [
            ("Moete iru! Dero! Dero!", "We're burning! Get out! Get out!"),
            ("Hi da! Zen'in dasshutsu!", "Fire! All out!"),
            ("Enjō da! Tobidase!", "She's ablaze! Jump for it!"),
        ],
        "v_fire_engine": [
            ("Kikanshitsu ni hi da!", "Fire in the engine!"),
            ("Hatsudōki ga moete iru!", "The engine's alight!"),
            ("Kikanshitsu kara kemuri da!", "Smoke from the engine room!"),
        ],
        "v_fire_fuel": [
            ("Nenryō ni hi ga tsuita!", "Fuel's alight!"),
            ("Abura ga moete iru!", "The fuel's burning!"),
            ("Nenryōsō ga moeru zo!", "The fuel tank's catching!"),
        ],
        "v_fire_racks": [
            ("Dan'yakuka ga kusubutte iru!", "The racks are smouldering!"),
            ("Dan'yaku kara kemuri da!", "Smoke from the ammunition!"),
            ("Tamaoki ga kusuburu! Abunai zo!", "The stowage is smouldering! Watch it!"),
        ],
        "v_fire_deck": [
            ("Ushiro no kanpan ga moete iru!", "We're alight on the back deck!"),
            ("Kōbu ni hi da!", "Fire on the rear!"),
            ("Kikan no ue ga moeteru zo!", "It's burning over the engine!"),
        ],
        "v_fire": [
            ("Kasai da!", "Fire!"),
            ("Hi da! Hi ga deta!", "Fire! She's caught!"),
            ("Shanai ni hi da!", "Fire inside!"),
        ],
        "v_fire_out": [
            ("Hi wa kieta!", "Fire's out!"),
            ("Chinka shita!", "Fire's under!"),
            ("Keshita zo! Mō daijōbu da!", "It's out! We're all right!"),
        ],
        "v_hatch_hull": [
            ("Ore no hatchi ga akan!", "My hatch is jammed!"),
            ("Sōjū-seki no tobira ga akanai!", "The driver's hatch won't open!"),
            ("Hatchi ga kande iru! Derarenai!", "Hatch is stuck! I can't get out!"),
        ],
        "v_hatch_turret": [
            ("Hōtō no hatchi ga ugokan!", "The turret hatch won't shift!"),
            ("Ue no tobira ga akanai!", "The top hatch won't open!"),
            ("Hōtō hatchi ga magatte iru!", "The turret hatch is buckled!"),
        ],
        "v_fuel_gone": [
            ("Nenryō wa kore de owari da. Zenbu nagaredeta.", "That's the last of the fuel - it's all run out of her."),
            ("Nenryō ga kireta. Mō itteki mo nai.", "Fuel's gone. Not a drop left."),
            ("Abura ga tsukita. Koko made da.", "Out of fuel. That's as far as she goes."),
        ],
        "v_seized": [
            ("Yakitsuita. Kikan wa owari da.", "She's seized solid. That's the engine."),
            ("Kikan ga yakitsuite ugokan.", "The engine's seized and won't turn."),
            ("Kanzen ni yakitsuita. Mō dame da.", "Seized right through. She's finished."),
        ],
        "v_boiling": [
            ("Kanetsu da! Chikara ga ochite iku!", "She's boiling - the engine's losing power!"),
            ("Kikan ga yakeru! Baryoku ga denai!", "Engine's overheating! No power!"),
            ("Ondo ga agarisugi da! Kikan ga yowaru!", "Temperature's far too high! The engine's failing!"),
        ],
        "tank_bail": [
            ("Zen'in gesha! Isoge!", "All crew dismount! Hurry!"),
            ("Sensha o sutero! Dero!", "Abandon the tank! Out!"),
            ("Mō ugokan! Soto e dero!", "She's done! Get outside!"),
            ("Dasshutsu da! Hatchi o akero!", "Bail out! Open the hatches!"),
        ],
        "tank_fire": [
            ("Hi ga mawaru zo! Tobidase!", "The fire's spreading! Jump!"),
            ("Enjō da! Zen'in soto e!", "She's burning! Everyone out!"),
            ("Moeru zo! Hayaku dero!", "She's going up! Out, quick!"),
            ("Dan'yaku ni hi ga mawaru! Nigero!", "It'll reach the ammunition! Run!"),
        ],
        # ------------------------------------------------------------ a landing from the sea
        "land_coxswain": [
            ("Orero! Tsugi no butai o mukae ni modoru!", "Off my boat! I'm going back for the next wave."),
            ("Hayaku orero! Fune o modosu zo!", "Off, quick! I'm taking her back!"),
            ("Zen'in jōriku! Daihatsu wa hikikaesu!", "Everyone ashore! The barge is going back!"),
            ("Guzuguzu suru na! Orero!", "Don't dawdle! Off!"),
        ],
        "land_beachmaster": [
            ("Hama kara dero! Deguchi e agare! Isoge!", "Get off the beach! Up to the exit - move!"),
            ("Hama de tomaru na! Oku e susume!", "Don't stop on the beach! Push inland!"),
            ("Suna no ue de katamaru na! Hashire!", "Don't bunch on the sand! Run!"),
            ("Koko wa mato da! Hama o hanarero!", "You're targets here! Clear the beach!"),
        ],
        "land_no_fire": [
            ("Fuka. Soko wa yūgun no naka da. Utanai.", "Negative. That is inside our own troops. Will not fire."),
            ("Shageki dekinai. Mikata ni chikasugiru.", "Cannot fire. Too close to our own men."),
            ("Kotowaru. Yūgun ni ataru. Shageki sezu.", "Refused. It would hit friendly troops. Not firing."),
            ("Fuka. Mikata no ichi da. Mokuhyō o kaero.", "Negative. That's a friendly position. Give another target."),
        ],
        "land_lookout": [
            ("Shūtei {n}-seki, {where} e mukatte kuru!", "{n} boats in line, coming in on {where}!"),
            ("{where} ni teki shūtei {n}-seki!", "{n} enemy landing craft on {where}!"),
            ("Jōriku-yō shūtei {n}, {where} ni sekkin!", "{n} landing craft closing {where}!"),
            ("Kuru zo! {where} e {n}-seki da!", "Here they come! {n} boats for {where}!"),
        ],
        # ------------------------------------------------------------ comrades
        "c_warn": [
            ("Miro! {dir}!", "Look! {dir}!"),
            ("Ki o tsukero! {dir} da!", "Watch out! {dir}!"),
            ("Oi! {dir} teki da, chikai zo!", "Hey! Enemy {dir}, close!"),
        ],
        "c_warn_sniper": [
            ("{dir} sogekihei ga iru! Deru na!", "There's a sniper {dir}! Stay in!"),
            ("Fusero! {dir} kara nerawarete iru!", "Down! He's on you from {dir}!"),
            ("{dir} sogeki da! Kage ni haire!", "Sniping {dir}! Get behind something!"),
        ],
        "c_warn_mg": [
            ("{dir} kijū da! Tatsu na!", "Machine gun {dir}! Don't stand!"),
            ("Mate! {dir} kijū ga matte iru!", "Wait! There's a gun waiting {dir}!"),
            ("{dir} kijū no shakai da! Maware!", "That's the gun's field of fire {dir}! Go round!"),
        ],
        "c_warn_tank": [
            ("{dir} sensha da! Kakurero!", "Tank {dir}! Hide!"),
            ("Sensha ga kuru! {dir}! Mizo ni haire!", "Tank coming! {dir}! Into the ditch!"),
            ("{dir} teki sensha! Ugoku na!", "Enemy tank {dir}! Keep still!"),
        ],
        "c_go": [
            ("Hashire! Ore ga osaeru!", "Run! I'll hold them down!"),
            ("Ike, ike! Engo shite iru!", "Go, go! I've got you covered!"),
            ("Ima no uchi da! Tobe!", "While you can! Jump to it!"),
        ],
        "c_arc": [
            ("Sōten shiro! Omae no hō wa ore ga miru!", "Load! I'll watch your side!"),
            ("Yukkuri naose. Mae wa ore ga utsu.", "Take your time clearing it. I'll fire to the front."),
            ("Tama o kometero! Sono aida wa makasero!", "Get loaded! Leave it to me till then!"),
        ],
        "c_mag": [
            ("Hora, tama da! Tore!", "Here, rounds! Take them!"),
            ("Ore no o wakeru! Tsukae!", "I'll split mine! Use them!"),
            ("Go-hatsu yaru! Daiji ni ute!", "Five rounds for you! Make them count!"),
        ],
        "c_drag": [
            ("Ore no kata ni tsukamare!", "Get hold of my shoulder!"),
            ("Hipparu zo! Gaman shiro!", "I'm pulling! Bear it!"),
            ("Oite wa ikan! Kage made hiku!", "I'm not leaving you! Dragging you to cover!"),
        ],
        "c_stay": [
            ("Ore ga tsuite iru. Anshin shiro.", "I'm with you. Rest easy."),
            ("Hitori ni wa sen. Koko ni iru.", "I won't leave you alone. I'm here."),
            ("Eisei-hei ga kuru made, hanaren zo.", "I'm not going till the medic comes."),
        ],
        "c_smoke": [
            ("Kemuri o taita! Ima da, sagare!", "Smoke's going! Now, fall back!"),
            ("Enmaku no kage kara hike!", "Pull out behind the smoke!"),
            ("Kemuri ga deta! Hashire!", "Smoke's up! Run!"),
        ],
        "c_pair": [
            ("Ore mo iku!", "I'm coming too!"),
            ("Hitori de iku na! Tsuite iku zo!", "Don't go alone! I'm with you!"),
            ("Omae no migi ni tsuku!", "I'll take your right!"),
        ],
        "c_gun": [
            ("Kijū wa ore ga kawaru!", "I'll take over the gun!"),
            ("Shashu ga taoreta! Jū o kase!", "Gunner's down! Give me the gun!"),
            ("Kijū o tomeru na! Ore ga utsu!", "Don't let the gun stop! I'll fire it!"),
        ],
        "c_rally": [
            ("Aitsu ni okureru na!", "Don't let {him|her} get ahead of us!"),
            ("Mita ka! Tsuzuke!", "See that! Follow on!"),
            ("{Ano otoko|Ano hito} o hitori de ikaseru na!", "Don't let that {man|woman} go alone!"),
        ],
        "c_grudge": [
            ("Shikata nai. Hora yo.", "Can't be helped. Here."),
            ("Kore kiri da zo. Tore.", "This once only. Take it."),
            ("Kaese to wa iwan. Motte ike.", "I shan't ask for it back. Take it away."),
        ],
        "c_shirk": [
            ("Aitsu no koto wa shiran.", "{He|She}'s no business of mine."),
            ("{Ano otoko|Ano hito} ni yaru mono wa nai.", "I've nothing to give that {man|woman}."),
            ("Hoka no yatsu ni tanome.", "Let {him|her} ask someone else."),
        ],
        "c_food": [
            ("Kanpan da. Kue.", "Hardtack. Eat."),
            ("Kore o kue. Kao-iro ga warui zo.", "Eat this. You look bad."),
            ("Nigirimeshi ga hitotsu aru. Wakeyō.", "I've one rice ball. We'll share it."),
        ],
        "c_water": [
            ("Nome. Kuchibiru ga warete iru zo.", "Drink. Your lips are cracked."),
            ("Suitō o mawasu. Hitokuchi zutsu da.", "I'm passing the canteen. A mouthful each."),
            ("Mizu da. Yukkuri nome.", "Water. Drink it slowly."),
        ],
        "c_wound": [
            ("Kizu o misero. Makinaosu.", "Show me the wound. I'll rebind it."),
            ("Chi ga nijinde iru. Hōtai o kaeyō.", "It's bleeding through. Let's change the dressing."),
            ("Ugoku na. Shimenaoshite yaru.", "Keep still. I'll tighten it for you."),
        ],
        "c_dig": [
            ("Kōtai da. Enpi o yokose.", "My turn. Hand over the spade."),
            ("Omae wa yasume. Ato wa ore ga horu.", "You rest. I'll dig the rest."),
            ("Futari de horeba hayai. Doke.", "Quicker with two. Shift over."),
        ],
        "c_stag": [
            ("Saki ni nero. Ore ga okite iru.", "You sleep first. I'll stay awake."),
            ("Me o tsubure. Mihari wa ore ga yaru.", "Shut your eyes. I'll do the watching."),
            ("Kon'ya no fushinban wa kawatte yaru.", "I'll take your watch tonight."),
        ],
        "c_wake": [
            ("Oi, okiro. Kōtai da.", "Hey, wake up. Your relief."),
            ("Omae no ban da. Shizuka datta.", "Your turn. It's been quiet."),
            ("Me o samase. Fushinban da.", "Wake yourself. Sentry duty."),
        ],
        "c_tip": [
            ("Tabako no hi wa te de kakuse.", "Cup your hand over a lit cigarette."),
            ("Onaji tokoro kara ni-do utsu na.", "Never fire twice from the same place."),
            ("Suitō wa asa made motasero.", "Make your canteen last till morning."),
        ],
        "c_story": [
            ("{Ano otoko|Ano hito} no hanashi o kiita ka? Hitori de kijū o tsubushita.", "Heard about {him|her}? Knocked out a machine gun alone."),
            ("Fushōsha o seotte modotta sō da. Tama no naka o da.", "Carried a wounded man back, they say. Through the fire."),
            ("Ore wa mita. {Ano otoko|Ano hito} wa ippo mo hikanakatta.", "I saw it. {He|She} didn't give a step."),
        ],
        "c_story_nick": [
            ("Minna ga {nick} to yobu yō ni natta.", "Everyone's taken to calling {him|her} {nick}."),
            ("{nick} ka. Ii na da. Niatte iru.", "{nick}, eh. A good name. It fits."),
            ("Chūtai-jū ga {nick} no hanashi da.", "The whole company's talking about {nick}."),
        ],
        "c_shame": [
            ("{Ano otoko|Ano hito} wa senyū o oite nigeta.", "{He|She} left {his|her} comrades and ran."),
            ("Mita zo. Ichiban saki ni sagatta.", "I saw. {He|She} was first to fall back."),
            ("Aitsu to wa gō o tomo ni sen.", "I'll not share a hole with {him|her}."),
        ],
        "c_word": [
            ("Shōtai-chō ni omae no koto o mōshiageta.", "I reported what you did to the platoon leader."),
            ("Omae no na o hanchō ni dashite oita.", "I gave your name to the squad leader."),
            ("Ue ni wa ore kara hanashite aru.", "I've spoken to those above."),
        ],
        "c_suit": [
            ("Iran no ka. Nara ii.", "Don't want it? Very well."),
            ("Suki ni shiro. Koko ni oku.", "As you please. I'll leave it here."),
            ("Muri ni to wa iwan.", "I won't press you."),
        ],
        "c_owe": [
            ("Tasukatta. Kondo wa ore no ban da.", "That saved me. Next time it's my turn."),
            ("Kono kari wa kanarazu kaesu.", "I'll pay this back, depend on it."),
            ("On ni kiru zo.", "I'm in your debt."),
        ],
        "c_report": [
            ("Hōkoku ga arimasu.", "I have a report."),
            ("Buntai no ken, mōshiagemasu.", "Concerning the section, sir."),
            ("Jōkyō hōkoku de arimasu.", "Situation report, sir."),
        ],
        "c_request": [
            ("Hitotsu onegai shimasu.", "One request, sir."),
            ("Mōshiagetai koto ga arimasu.", "There is something I wish to say, sir."),
            ("O-jikan o itadakemasu ka.", "May I have a moment, sir?"),
        ],
        "c_wont": [
            ("{name} wa tachimasen. Nani o itte mo dame desu.", "{name} won't get up. Nothing I say moves {him|her}."),
            ("{name} ga gō kara demasen.", "{name} won't come out of {his|her} hole."),
            ("{name} wa mō tsukaemasen. Me ga shinde imasu.", "{name}'s no more use. {His|Her} eyes are dead."),
        ],
        "c_newman": [
            ("Shinpei ga naite imasu.", "The new {man|girl} is crying."),
            ("Hojūhei wa kuchi mo kikemasen.", "The replacement can't even speak."),
            ("Shonenhei ga jū o otoshimashita. Furuete imasu.", "The first-year {man|girl} dropped {his|her} rifle. {He|She}'s shaking."),
        ],
        "c_sentries": [
            ("Hoshō wa haichi shimashita.", "Sentries are in place, sir."),
            ("Fushinban, ijō arimasen.", "The watch has nothing to report, sir."),
            ("Mihari o ni-kasho ni tatemashita.", "I've posted look-outs in two places."),
        ],
        "c_done_it": [
            ("Sude ni sumasemashita.", "It is already done, sir."),
            ("Katte nagara, yatte okimashita.", "I took the liberty of doing it, sir."),
            ("Matte orarenai no de, shochi shimashita.", "It couldn't wait, so I dealt with it."),
        ],
        "c_runner": [
            ("Denrei de arimasu. Dochira e?", "Runner, sir. Where to?"),
            ("Denrei, junbi yoshi.", "Runner ready, sir."),
            ("Denrei desu. Hashirimasu.", "Runner, sir. I'll run it."),
        ],
        "c_orderly": [
            ("Meshi desu. Atatakai uchi ni.", "Rice, sir. While it's warm."),
            ("Yu o wakashimashita. Dōzo.", "I've boiled water, sir. Please."),
            ("Sukoshi de mo meshiagatte kudasai.", "Please eat something, sir, however little."),
        ],
        "c_signals": [
            ("Chūtai kara denwa desu.", "Company on the telephone, sir."),
            ("Musen ga haitte imasu.", "A wireless message coming in, sir."),
            ("Dentatsu ga todokimashita.", "A message has arrived, sir."),
        ],
        "c_stripes_proud": [
            ("Gunsō da na. Ore mo hana ga takai.", "A sergeant now. I'm proud of it myself."),
            ("Yatto omae no ban ga kita ka. Medetai.", "Your turn at last. Good for you."),
            ("Sono hoshi wa omae ni fusawashii.", "Those stars belong on you."),
        ],
        "c_stripes_cool": [
            ("Erakunatta na. Mā, yoroshiku tanomu.", "Gone up in the world. Well, be good to us."),
            ("Gunsō-dono, ka. Kinō made senyū datta ga.", "'Sergeant', is it. A comrade until yesterday."),
            ("Hoshi ga fuete mo, meshi wa onaji da zo.", "More stars, same rice, mind."),
        ],
        "c_commission": [
            ("Shōi-dono to yobu no ka. Narenai na.", "So I call you Lieutenant. I'll never get used to it."),
            ("Shōkō ni natte mo, oretachi o wasureru na.", "Officer or not, don't forget us."),
            ("Guntō ga niau yō ni naru made, shinu na yo.", "Don't get killed before the sword suits you."),
        ],
        "c_checks": [
            ("Omae no buntai wa dō da?", "How's your section?"),
            ("Buka wa motte iru ka?", "Are your men holding up?"),
            ("Komatte iru koto wa nai ka? Ie.", "Any trouble? Out with it."),
        ],
        "c_advise": [
            ("Shōtai-chō dono, osore nagara -", "Platoon leader, with respect -"),
            ("Shōtai-chō dono, iken gushin itashimasu.", "Platoon leader, I beg to offer an opinion."),
            ("Hitokoto, mōshiagete yoroshii desu ka.", "May I say one word, sir?"),
            ("Shōtai-chō dono, jibun no kangae desu ga -", "Platoon leader, it is only my own thought, but -"),
            ("Sashidegamashii yō desu ga, shōtai-chō dono.", "It may be forward of me, sir."),
        ],
        # ------------------------------------------------------------ needs
        "n_ask_food": [
            ("Nanika kuu mono wa nai ka?", "Have you anything to eat?"),
            ("Kanpan hitotsu de ii. Kurenai ka.", "One biscuit will do. Can you spare it?"),
            ("Hara ga hette ugoken. Sukoshi wakete kure.", "Too hungry to move. Share a little."),
            ("Meshi ga nokotte itara, tanomu.", "If you've any rice left, I beg you."),
            ("Kinō kara kutte inai n da. Nanika nai ka.", "I've not eaten since yesterday. Anything?"),
        ],
        "n_ask_water": [
            ("Mizu o hitokuchi kurenai ka.", "Could I have a mouthful of water?"),
            ("Suitō ga kara da. Sukoshi tanomu.", "My canteen's empty. A little, please."),
            ("Nodo ga yakeru. Mizu wa nai ka.", "My throat's burning. Any water?"),
            ("Hitokuchi de ii. Nomasete kure.", "One mouthful. Let me drink."),
            ("Mizu ga attara wakete kure.", "If you've water, share it."),
        ],
        "n_share": [
            ("Ore no bun da. Kue.", "This is my ration. Eat."),
            ("Ore wa ii. Omae ga kue.", "I'm all right. You eat it."),
            ("Hanchō no meshi da. Enryo suru na.", "It's your squad leader's rice. Don't hold back."),
            ("Kutte oke. Ore wa ato de ii.", "Eat up. I can wait."),
            ("Omae no hō ga hette iru. Tore.", "You're hungrier than I am. Take it."),
        ],
        "n_sleep": [
            ("Nero. Tatta mama nemutte iru zo.", "Sleep. You're asleep on your feet."),
            ("Yoko ni nare. Meirei da.", "Lie down. That's an order."),
            ("Ichijikan nero. Okoshite yaru.", "Sleep an hour. I'll wake you."),
            ("Sono me ja tsukaimono ni naran. Nete koi.", "You're no use with those eyes. Go and sleep."),
            ("Sukoshi nemure. Ato wa ore ga miru.", "Get some sleep. I'll see to the rest."),
        ],
    },
    "zh": {
        # ------------------------------------------------------------ a leader, and what his men make of him
        "lead_frontal": [
            ("Qǐlái! Zhèngmiàn chōng! Gēn wǒ shàng!", "Up! Straight at them! Follow me!", "起来！正面冲！跟我上！"),
            ("Bié guǎn jīqiāng! Wǎng qián!", "Never mind the gun! Forward!", "别管机枪！往前！"),
            ("Dōu qǐlái! Yìng chōng shàng qù!", "On your feet! We go straight in!", "都起来！硬冲上去！"),
        ],
        "lead_freeze": [
            ("Pā zhe! Jiù... pā zhe!", "Stay down! Just... stay down!", "趴着！就……趴着！"),
            ("Děng. Děng mìnglìng.", "Wait. Wait for orders.", "等。等命令。"),
            ("Shéi yě bié dòng!", "Nobody move!", "谁也别动！"),
        ],
        "lead_bolt": [
            ("Tuì! Dōu wǎng hòu tuì!", "Back! Everybody back!", "退！都往后退！"),
            ("Zhèr dāi bù zhù! Kuài zǒu!", "We can't stay here! Get out!", "这儿呆不住！快走！"),
            ("Chè! Kuài chè xià qù!", "Pull back! Pull back!", "撤！快撤下去！"),
        ],
        "lead_bunch": [
            ("Kào lǒng! Dōu kào dào wǒ zhèr!", "Close up! Close up on me!", "靠拢！都靠到我这儿！"),
            ("Bié sàn! Gēn jǐn wǒ!", "Keep together! On me!", "别散！跟紧我！"),
            ("Bié lā kāi! Dōu wéi guò lái!", "Don't spread out! Gather round!", "别拉开！都围过来！"),
        ],
        "men_doubt": [
            ("Tā zǎowǎn bǎ zánmen dōu hài sǐ.", "{He|She}'ll get us all killed.", "他早晚把咱们都害死。"),
            ("Shéi ràng tā dāng de bānzhǎng?", "Who made {him|her} squad leader?", "谁让他当的班长？"),
            ("Zài lái yī huí, wǒ jiù bù qǐlái le.", "Once more like that and I'm not getting up.", "再来一回，我就不起来了。"),
        ],
        "men_trust": [
            ("Bānzhǎng dǒng háng.", "The squad leader knows {his|her} business.", "班长懂行。"),
            ("Gēn zhe tā. Tā néng bǎ zánmen dài chū qù.", "Stick with {him|her}. {He|She}'ll bring us through.", "跟着他。他能把咱们带出去。"),
            ("Wǒ shuō le ba, tā huì rào guò qù.", "Told you {he|she}'d take us round it.", "我说了吧，他会绕过去。"),
        ],
        "o_halfhearted": [
            ("Shì shi kàn ba. Fēi dǎ bù kě de huà.", "We'll try it. If we must.", "试试看吧。非打不可的话。"),
            ("Shì. ...Xiànzài? Jiù xiànzài?", "Yes, sir. ...Now? This minute?", "是。……现在？就现在？"),
            ("Wǒmen shàng. Bié zhǐwàng tài duō.", "We'll go. Don't expect much.", "我们上。别指望太多。"),
        ],
        "about_leader_fine": [
            ("{n} bānzhǎng? Méi bǐ tā qiáng de. Shéi néng dài zánmen huó zhe chū qù, jiù shì tā.",
             "Squad leader {n}? None better. If anyone gets us out alive, it's {him|her}.",
             "{n}班长？没比他强的。谁能带咱们活着出去，就是他。"),
            ("{n} bānzhǎng dào nǎr wǒ gēn dào nǎr. Tā bù bái bái ná rén tián.",
             "I'd follow squad leader {n} anywhere. {He|She} doesn't throw men away.",
             "{n}班长到哪儿我跟到哪儿。他不白白拿人填。"),
            ("Néng gēn {n} bānzhǎng, shì wǒ de fúqi.", "It's my luck to be under squad leader {n}.", "能跟{n}班长，是我的福气。"),
        ],
        "about_leader_ok": [
            ("{n} bānzhǎng hái xíng. Dǒng háng. Bù mào bù gāi mào de xiǎn.",
             "Squad leader {n}'s all right. Knows {his|her} job. Takes no needless chances.",
             "{n}班长还行。懂行。不冒不该冒的险。"),
            ("{n} bānzhǎng? Còuhe. Wǒ jiàn guo gèng zāo de.", "Squad leader {n}? {He|She}'ll do. I've seen worse.",
             "{n}班长？凑合。我见过更糟的。"),
            ("{n} bānzhǎng bù dǎ rén, bù kè xiǎng. Gòu le.", "Squad leader {n} doesn't beat us or dock the pay. That's enough.",
             "{n}班长不打人，不克饷。够了。"),
        ],
        "about_leader_bad": [
            ("{n} bānzhǎng zǎowǎn bǎ zánmen dōu sòng diào. Bié wǎng wài shuō.",
             "Squad leader {n} will be the death of us all. Keep it to yourself.",
             "{n}班长早晚把咱们都送掉。别往外说。"),
            ("Qù wèn wèn {n} bānzhǎng yǐjīng diū diào de nà xiē rén.", "Go and ask the ones squad leader {n} has already lost.",
             "去问问{n}班长已经丢掉的那些人。"),
            ("Yī tīng {n} bānzhǎng xià mìnglìng, wǒ xīn jiù liáng.", "When squad leader {n} gives an order my heart goes cold.",
             "一听{n}班长下命令，我心就凉。"),
        ],
        "about_leader_overpromoted": [
            ("{n} bānzhǎng dāng fù bānzhǎng tǐng hǎo. Gāi ràng tā jiēzhe dāng.",
             "Squad leader {n} made a good assistant. They should have left {him|her} one.",
             "{n}班长当副班长挺好。该让他接着当。"),
            ("{n} bānzhǎng kàn dìtú xiàng kàn tiānshū.", "Squad leader {n} reads a map like a book from heaven.",
             "{n}班长看地图像看天书。"),
            ("{n} bānzhǎng zìjǐ dǎ zhàng xíng, dài rén bù xíng.", "Squad leader {n} can fight. {He|She} can't lead.",
             "{n}班长自己打仗行，带人不行。"),
        ],
        "about_leader_appointee": [
            ("{n} bānzhǎng shī bù yǒu rén. Jiù zhème lái de.", "Squad leader {n} knows someone at division. That's how {he|she} came.",
             "{n}班长师部有人。就这么来的。"),
            ("{n} bānzhǎng shàng ge yuè hái zuò bàngōngzhuō. Kàn de chū lái.", "Squad leader {n} sat at a desk last month. It shows.",
             "{n}班长上个月还坐办公桌。看得出来。"),
            ("{n} bānzhǎng shì zhǎngguān de tóngxiāng. Bié de méiyǒu.", "Squad leader {n} is from the commander's home county. Nothing else to {him|her}.",
             "{n}班长是长官的同乡。别的没有。"),
        ],
        "about_leader_coward": [
            ("Nǐ kàn chū lái méiyǒu? Qiāng xiǎng de dìfang méi {n} bānzhǎng.",
             "Have you noticed? Squad leader {n} is never where the firing is.",
             "你看出来没有？枪响的地方没{n}班长。"),
            ("Tóu yī qiāng xiǎng, {n} bānzhǎng dì yī gè pā xià, zuìhòu yī gè qǐlái.",
             "First shot, squad leader {n} is first down and last up.",
             "头一枪响，{n}班长第一个趴下，最后一个起来。"),
            ("{n} bānzhǎng de shēngyīn zǒng zài hòutou.", "Squad leader {n}'s voice is always behind us.",
             "{n}班长的声音总在后头。"),
        ],
        "about_leader_drunk": [
            ("Gēn {n} bānzhǎng zǒu zhīqián, xiān wén wén tā de zuǐ.", "Smell {his|her} breath before you follow squad leader {n}.",
             "跟{n}班长走之前，先闻闻他的嘴。"),
            ("{n} bānzhǎng shuǐhú lǐ bù shì shuǐ. Shéi dōu zhīdào.", "That's not water in squad leader {n}'s canteen. Everyone knows.",
             "{n}班长水壶里不是水。谁都知道。"),
            ("{n} bānzhǎng bù hē jiǔ shǒu jiù dǒu.", "Squad leader {n}'s hands shake without a drink.",
             "{n}班长不喝酒手就抖。"),
        ],
        "about_leader_martinet": [
            ("Jìngōng qián yī yè, {n} bānzhǎng hái jiào wǒmen cā kòuzi.",
             "The night before the attack squad leader {n} had us polishing buttons.",
             "进攻前一夜，{n}班长还叫我们擦扣子。"),
            ("{n} bānzhǎng zhǐ rèn cāodiǎn, bù kàn dìxíng.", "With squad leader {n} it's the drill book, never the ground.",
             "{n}班长只认操典，不看地形。"),
            ("Zǐdàn fēi zhe, {n} bānzhǎng hái guǎn nǐ fēngjìkòu.", "Bullets flying, and squad leader {n} minds your collar hook.",
             "子弹飞着，{n}班长还管你风纪扣。"),
        ],
        "about_leader_glory": [
            ("{n} bānzhǎng xiǎng yào xūnzhāng. Ná wǒmen qù huàn.", "Squad leader {n} wants a medal. We're what {he|she} pays with.",
             "{n}班长想要勋章。拿我们去换。"),
            ("Shénme chāishi {n} bānzhǎng dōu qiǎng. Xiān shàng de shì wǒmen.",
             "Squad leader {n} grabs every job going. We're the ones who go first.",
             "什么差事{n}班长都抢。先上的是我们。"),
            ("{n} bānzhǎng de gōngláo, shì dìxiōngmen de mìng.", "Squad leader {n}'s credit is {his|her} men's lives.",
             "{n}班长的功劳，是弟兄们的命。"),
        ],
        "about_leader_cynic": [
            ("Dōu yīyàng. Shàngtou shuō shénme tā gàn shénme, sǐ de shì zánmen.",
             "They're all the same. {He|She} does what {he|she}'s told and we do the dying.",
             "都一样。上头说什么他干什么，死的是咱们。"),
            ("{n} bānzhǎng? Dāng guān de méi yī gè hǎo dōngxi.", "Squad leader {n}? There's not a good one among them.",
             "{n}班长？当官的没一个好东西。"),
            ("Hǎo bānzhǎng sǐ de zǎo. Huài de huó de cháng.", "Good squad leaders die early. Bad ones live long.",
             "好班长死得早。坏的活得长。"),
        ],
        "repute_natural": [
            ("Tīng shuō tā shì quán lián qiāngfǎ zuì hǎo de, zìjǐ cóng lái bù tí.",
             "They say {he|she}'s the best shot in the company and never mentions it.",
             "听说他是全连枪法最好的，自己从来不提。"),
            ("Bān lǐ yǐjīng zài jiǎng tā de gùshi le. Dà bàn shì zhēn de.",
             "The squad tells stories about {him|her} already. Most are true.",
             "班里已经在讲他的故事了。大半是真的。"),
            ("Dōu shuō tā tiānshēng shì dāng bīng de liào.", "Everyone says {he|she} was born to soldier.",
             "都说他天生是当兵的料。"),
        ],
        "repute_dud": [
            ("Bān lǐ bǎ tā fàng zài hài bù liǎo rén de dìfang.", "The squad keeps {him|her} where {he|she} can't hurt anybody.",
             "班里把他放在害不了人的地方。"),
            ("Tīng shuō tā tóu yī huí kāi qiāng jiù bì shàng yǎn, zài méi zhēng kāi.",
             "They say {he|she} shut {his|her} eyes the first time {he|she} fired and never opened them.",
             "听说他头一回开枪就闭上眼，再没睁开。"),
            ("Yī dǎ qǐlái, tā jiù bù zhī duǒ nǎr qù le.", "Once it starts, nobody knows where {he|she} hides.",
             "一打起来，他就不知躲哪儿去了。"),
        ],
        "repute_leader": [
            ("Tā de bīng néng gēn tā tiào hǎi.", "{His|Her} men would follow {him|her} into the sea.", "他的兵能跟他跳海。"),
            ("Tīng shuō quán yíng shù tā bān sǐ de rén zuì shǎo.", "They say {his|her} squad has lost the fewest in the battalion.",
             "听说全营数他班死的人最少。"),
            ("Tā bù hǎn bù mà, dìxiōngmen dōu tīng tā de.", "{He|She} never shouts or curses, and they all obey {him|her}.",
             "他不喊不骂，弟兄们都听他的。"),
        ],
        "repute_hopeless": [
            ("Tā zìjǐ de bīng bù xìn tā. Kàn tāmen qǐlái duō màn jiù zhīdào.",
             "{His|Her} own men don't trust {him|her}. Watch how slowly they get up.",
             "他自己的兵不信他。看他们起来多慢就知道。"),
            ("Bān lǐ gěi tā qǐ le ge wàihào. Bù dāng miàn jiào.", "The squad has a name for {him|her}. Not to {his|her} face.",
             "班里给他起了个外号。不当面叫。"),
            ("Tā yī xià mìnglìng, dìxiōngmen jiù nǐ kàn wǒ wǒ kàn nǐ.", "{He|She} gives an order and the men look at one another.",
             "他一下命令，弟兄们就你看我我看你。"),
        ],
        "repute_killer": [
            ("Tā shǒu shàng de guǐzi bǐ shéi dōu duō. Méi rén wèn.", "{He|She}'s killed more Japs than anyone here. Nobody asks.",
             "他手上的鬼子比谁都多。没人问。"),
            ("Tīng shuō tā yòng dàdāo kǎn guo hǎo jǐ gè. Tā zìjǐ bù shuō.", "Several with the big sword, they say. {He|She} doesn't speak of it.",
             "听说他用大刀砍过好几个。他自己不说。"),
            ("Kàn tā nà shuāng yǎn. Zǎo jiù bù shǔ shù le.", "Look at {his|her} eyes. {He|She} stopped counting long ago.",
             "看他那双眼。早就不数数了。"),
        ],
        # ------------------------------------------------------------ a tank's crew
        "v_stall": [
            ("Xīhuǒ le! Chóngxīn fādòng!", "She's stalled! Starting her again!", "熄火了！重新发动！"),
            ("Fādòngjī tíng le! Zài dǎ huǒ!", "Engine's stopped! Trying again!", "发动机停了！再打火！"),
        ],
        "v_gun_runback": [
            ("Pàoguǎn tuì huí qù bù chū lái! Pào wán le!", "She's run back and stayed back! The gun's finished!", "炮管退回去不出来！炮完了！"),
            ("Pào bù fù jìn! Dǎ bù liǎo le!", "The gun won't run out! Can't fire!", "炮不复进！打不了了！"),
        ],
        "v_track_out_l": [
            ("Zuǒ lǚdài duàn le! Zǒu bù liǎo le!", "Track's gone, left side! We're not going anywhere!", "左履带断了！走不了了！"),
            ("Zuǒbiān lǚdài diào le! Dòng bù liǎo!", "Left track's off! Can't move!", "左边履带掉了！动不了！"),
        ],
        "v_track_out_r": [
            ("Yòu lǚdài duàn le! Zǒu bù liǎo le!", "Track's gone, right side! We're not going anywhere!", "右履带断了！走不了了！"),
            ("Yòubiān lǚdài diào le! Dòng bù liǎo!", "Right track's off! Can't move!", "右边履带掉了！动不了！"),
        ],
        "v_track_out": [
            ("Lǚdài duàn le! Zǒu bù liǎo le!", "Track's gone! We're not going anywhere!", "履带断了！走不了了！"),
            ("Lǚdài bèi dǎ diào le! Tíng zhè le!", "They've shot the track off! We're stuck!", "履带被打掉了！停这了！"),
        ],
        "v_track_hit": [
            ("Xíngzǒu jīgòu zhòng dàn! Tuō zhe zǒu ne!", "Running gear's hit! She's dragging!", "行走机构中弹！拖着走呢！"),
            ("Fùzhònglún huài le! Chē wǎng yī biān piān!", "Road wheel's hit! She's pulling to one side!", "负重轮坏了！车往一边偏！"),
        ],
        "v_engine_out": [
            ("Fādòngjī wán le!", "Engine's gone!", "发动机完了！"),
            ("Fādòngjī bèi dǎ huài le!", "The engine's knocked out!", "发动机被打坏了！"),
        ],
        "v_engine_hit": [
            ("Fādòngjī zhòng dàn! Zhuàn de bù duì!", "Engine's hit! She's running rough!", "发动机中弹！转得不对！"),
            ("Fādòngjī zhí chuǎn!", "The engine's coughing!", "发动机直喘！"),
        ],
        "v_trans_out": [
            ("Biànsùxiāng suì le! Kāi bù dòng!", "Transmission's smashed! She won't move!", "变速箱碎了！开不动！"),
            ("Biànsùxiāng dǎ huài le! Zǒu bù liǎo!", "Transmission's knocked out! Can't go!", "变速箱打坏了！走不了！"),
        ],
        "v_trans_hit": [
            ("Kǎ zài dī dǎng le!", "Jammed in low gear!", "卡在低挡了！"),
            ("Huàn bù liǎo dǎng!", "Can't change gear!", "换不了挡！"),
        ],
        "v_rad_out": [
            ("Shuǐxiāng dǎ chuān le! Zài kāi jiù kāi guō!", "Radiator's holed! Drive her and she'll boil!", "水箱打穿了！再开就开锅！"),
            ("Shuǐxiāng huài le! Bù néng kāi!", "Radiator's gone! Can't drive her!", "水箱坏了！不能开！"),
        ],
        "v_rad_hit": [
            ("Lòu shuǐ le!", "We're losing water!", "漏水了！"),
            ("Shuǐxiāng zài lòu!", "The radiator's leaking!", "水箱在漏！"),
        ],
        "v_gun_out": [
            ("Pào bèi dǎ huài le!", "The gun's knocked out!", "炮被打坏了！"),
            ("Zhǔ pào bù néng yòng le!", "Main gun's out of action!", "主炮不能用了！"),
        ],
        "v_gun_hit": [
            ("Pào shòu sǔn le! Hòuzuò bù duì!", "Gun's damaged! The recoil's wrong!", "炮受损了！后坐不对！"),
            ("Pàoguǎn zhòng dàn! Xiǎoxīn dǎ!", "Barrel's hit! Fire her carefully!", "炮管中弹！小心打！"),
        ],
        "v_turret_out": [
            ("Pàotǎ kǎ sǐ le!", "Turret's jammed!", "炮塔卡死了！"),
            ("Pàotǎ zhuàn bù dòng!", "Turret won't turn!", "炮塔转不动！"),
        ],
        "v_turret_hit": [
            ("Zuòquān kǎ zhù le! Yòng shǒu yáo!", "Ring's fouled! Cranking by hand!", "座圈卡住了！用手摇！"),
            ("Pàotǎ fā sè! Shǒu yáo!", "Turret's stiff! Hand crank!", "炮塔发涩！手摇！"),
        ],
        "v_traverse": [
            ("Fāngxiàngjī huài le! Yòng shǒu yáo!", "Traverse is dead! Cranking by hand!", "方向机坏了！用手摇！"),
            ("Diàn zhuàn bù líng le! Shǒu yáo pàotǎ!", "Power traverse gone! Hand-cranking the turret!", "电转不灵了！手摇炮塔！"),
        ],
        "v_sight_out": [
            ("Miáozhǔnjìng suì le! Wǒ shùn pàoguǎn miáo!", "Sight's smashed! I'm laying over the barrel!", "瞄准镜碎了！我顺炮管瞄！"),
            ("Miáozhǔnjìng méi le! Píng yǎn dǎ!", "Sight's gone! Firing by eye!", "瞄准镜没了！凭眼打！"),
        ],
        "v_sight_hit": [
            ("Miáozhǔnjìng liè le!", "Sight's cracked!", "瞄准镜裂了！"),
            ("Miáozhǔnjìng zhèn wāi le!", "The sight's knocked out of line!", "瞄准镜震歪了！"),
        ],
        "v_optics_out": [
            ("Qiánwàngjìng quán huài le! Wǒ shénme yě kàn bù jiàn!", "Periscopes are gone! I'm blind in here!", "潜望镜全坏了！我什么也看不见！"),
            ("Kàn bù dào wàimiàn! Qiánwàngjìng méi le!", "Can't see out! No periscopes!", "看不到外面！潜望镜没了！"),
        ],
        "v_optics_hit": [
            ("Qiánwàngjìng liè le!", "Periscope's cracked!", "潜望镜裂了！"),
            ("Guāncháfèng zhòng dàn! Kàn bù qīng!", "Vision slit's hit! Can't see clearly!", "观察缝中弹！看不清！"),
        ],
        "v_radio_out": [
            ("Diàntái huài le!", "Radio's dead!", "电台坏了！"),
            ("Diàntái méi shēng le!", "The set's gone silent!", "电台没声了！"),
        ],
        "v_radio_hit": [
            ("Tiānxiàn dǎ diào le!", "The aerial's gone!", "天线打掉了！"),
            ("Diàntái jìng shì zá yīn!", "Nothing but static on the set!", "电台净是杂音！"),
        ],
        "v_fuel": [
            ("Yóuxiāng dǎ chuān le! Wǒ wén dào qìyóu wèi!", "Fuel tank's holed! I can smell petrol!", "油箱打穿了！我闻到汽油味！"),
            ("Lòu yóu le! Xiǎoxīn huǒ!", "Fuel's leaking! Mind any flame!", "漏油了！小心火！"),
        ],
        "v_ammo": [
            ("Dànyào jià zhòng dàn!", "Hit in the racks!", "弹药架中弹！"),
            ("Dǎ zhòng pàodàn le!", "They've hit the shells!", "打中炮弹了！"),
        ],
        "v_mg_out": [
            ("Jīqiāng huài le!", "Machine gun's out!", "机枪坏了！"),
            ("Chē shàng jīqiāng dǎ bù xiǎng le!", "The hull gun won't fire!", "车上机枪打不响了！"),
        ],
        "v_burning": [
            ("Zháohuǒ le! Chū qù! Kuài chū qù!", "We're burning! Get out! Get out!", "着火了！出去！快出去！"),
            ("Chē shāo qǐlái le! Dōu tiào chē!", "She's ablaze! Everybody jump!", "车烧起来了！都跳车！"),
        ],
        "v_fire_engine": [
            ("Fādòngjī zháohuǒ le!", "Fire in the engine!", "发动机着火了！"),
            ("Fādòngjī cāng mào yān le!", "Smoke from the engine room!", "发动机舱冒烟了！"),
        ],
        "v_fire_fuel": [
            ("Yóu zháo le!", "Fuel's alight!", "油着了！"),
            ("Yóuxiāng shāo qǐlái le!", "The fuel tank's burning!", "油箱烧起来了！"),
        ],
        "v_fire_racks": [
            ("Dànyào jià zài mào yān!", "The racks are smouldering!", "弹药架在冒烟！"),
            ("Pàodàn nàr mào yān le! Xiǎoxīn!", "Smoke from the shells! Watch it!", "炮弹那儿冒烟了！小心！"),
        ],
        "v_fire_deck": [
            ("Chē hòu bù zháohuǒ le!", "We're alight on the back deck!", "车后部着火了！"),
            ("Hòu jiǎbǎn shāo qǐlái le!", "The rear deck's burning!", "后甲板烧起来了！"),
        ],
        "v_fire": [
            ("Qǐ huǒ le!", "Fire!", "起火了！"),
            ("Chē lǐ yǒu huǒ!", "Fire inside!", "车里有火！"),
        ],
        "v_fire_out": [
            ("Huǒ miè le!", "Fire's out!", "火灭了！"),
            ("Pū miè le! Méi shì le!", "It's out! We're all right!", "扑灭了！没事了！"),
        ],
        "v_hatch_hull": [
            ("Wǒ de cāngmén kǎ zhù le!", "My hatch is jammed!", "我的舱门卡住了！"),
            ("Jiàshǐ cāngmén dǎ bù kāi!", "The driver's hatch won't open!", "驾驶舱门打不开！"),
        ],
        "v_hatch_turret": [
            ("Pàotǎ cāngmén tuī bù dòng!", "The turret hatch won't shift!", "炮塔舱门推不动！"),
            ("Dǐng mén dǎ bù kāi!", "The top hatch won't open!", "顶门打不开！"),
        ],
        "v_fuel_gone": [
            ("Yóu méi le. Quán lòu guāng le.", "That's the last of the fuel. It's all run out of her.", "油没了。全漏光了。"),
            ("Yī dī yóu yě méiyǒu le.", "Not a drop of fuel left.", "一滴油也没有了。"),
        ],
        "v_seized": [
            ("Bào sǐ le. Fādòngjī bàofèi le.", "She's seized solid. That's the engine.", "抱死了。发动机报废了。"),
            ("Fādòngjī yǎo sǐ le. Zhuàn bù dòng.", "The engine's seized. It won't turn.", "发动机咬死了。转不动。"),
        ],
        "v_boiling": [
            ("Kāi guō le! Fādòngjī méi jìn le!", "She's boiling! The engine's losing power!", "开锅了！发动机没劲了！"),
            ("Shuǐ wēn tài gāo! Mǎlì diào le!", "Water's far too hot! Power's dropping!", "水温太高！马力掉了！"),
        ],
        "tank_bail": [
            ("Dōu xià chē! Kuài!", "All crew out! Quick!", "都下车！快！"),
            ("Chē bù xíng le! Tiào chē!", "She's done for! Jump!", "车不行了！跳车！"),
        ],
        "tank_fire": [
            ("Huǒ shàng lái le! Tiào chē!", "The fire's on us! Jump!", "火上来了！跳车！"),
            ("Yào bào le! Kuài pǎo!", "She'll blow! Run!", "要爆了！快跑！"),
        ],
        # ------------------------------------------------------------ a landing from the sea
        "land_coxswain": [
            ("Dōu xià chuán! Wǒ hái yào huí qù jiē xià yī bō!", "Off my boat! I'm going back for the next wave!", "都下船！我还要回去接下一波！"),
            ("Kuài xià! Chuán yào diàotóu le!", "Off, quick! The boat's turning back!", "快下！船要掉头了！"),
        ],
        "land_beachmaster": [
            ("Líkāi hǎitān! Wǎng chūkǒu pǎo! Kuài!", "Get off the beach! Up to the exit! Move!", "离开海滩！往出口跑！快！"),
            ("Bié zài shātān shàng tíng! Wǎng lǐ chōng!", "Don't stop on the sand! Push inland!", "别在沙滩上停！往里冲！"),
        ],
        "land_no_fire": [
            ("Bù xíng. Nà shì wǒ jūn wèizhi. Bù kāi pào.", "Negative. That is our own troops' position. Will not fire.", "不行。那是我军位置。不开炮。"),
            ("Bù néng dǎ. Lí zìjǐ rén tài jìn.", "Cannot fire. Too close to our own men.", "不能打。离自己人太近。"),
        ],
        "land_lookout": [
            ("{n} tiáo chuán pái chéng yī xiàn, chòng {where} lái le!", "{n} boats in line, coming in on {where}!", "{n}条船排成一线，冲{where}来了！"),
            ("{where} fāngxiàng, dí dēnglùtǐng {n} sōu!", "{n} enemy landing craft towards {where}!", "{where}方向，敌登陆艇{n}艘！"),
        ],
        # ------------------------------------------------------------ comrades
        "c_warn": [
            ("Kàn! {dir}!", "Look! {dir}!", "看！{dir}！"),
            ("Xiǎoxīn! {dir} yǒu dírén!", "Careful! Enemy {dir}!", "小心！{dir}有敌人！"),
        ],
        "c_warn_sniper": [
            ("{dir} yǒu rén dǎ lěngqiāng! Bié lòu tóu!", "Someone sniping {dir}! Keep your head in!", "{dir}有人打冷枪！别露头！"),
            ("Pā xià! {dir} yǒu rén miáo zhe nǐ!", "Down! Someone {dir} has you in his sights!", "趴下！{dir}有人瞄着你！"),
        ],
        "c_warn_mg": [
            ("{dir} yǒu jīqiāng! Bié zhàn qǐlái!", "Machine gun {dir}! Don't stand up!", "{dir}有机枪！别站起来！"),
            ("Děng děng! {dir} jīqiāng děng zhe ne!", "Wait! The gun {dir} is waiting!", "等等！{dir}机枪等着呢！"),
        ],
        "c_warn_tank": [
            ("{dir} yǒu tǎnkè! Kuài duǒ!", "Tank {dir}! Hide!", "{dir}有坦克！快躲！"),
            ("Tǎnkè! {dir}! Xià gōu!", "Tank! {dir}! Into the ditch!", "坦克！{dir}！下沟！"),
        ],
        "c_go": [
            ("Pǎo! Wǒ dǐng zhe!", "Run! I'll hold them!", "跑！我顶着！"),
            ("Kuài shàng! Wǒ gěi nǐ dǎ yǎnhù!", "Up you go! I'm covering!", "快上！我给你打掩护！"),
        ],
        "c_arc": [
            ("Nǐ zhuāng nǐ de! Zhè biān yǒu wǒ!", "You load! I've got this side!", "你装你的！这边有我！"),
            ("Màn màn pái. Qiántou wǒ dǎ zhe.", "Take your time clearing it. I'm firing to the front.", "慢慢排。前头我打着。"),
        ],
        "c_mag": [
            ("Gěi nǐ wǔ fā! Shěng zhe dǎ!", "Five rounds for you! Go easy!", "给你五发！省着打！"),
            ("Wǒ de fēn nǐ yī bàn!", "Half of mine for you!", "我的分你一半！"),
        ],
        "c_drag": [
            ("Bào zhù wǒ jiānbǎng!", "Hold on to my shoulder!", "抱住我肩膀！"),
            ("Wǒ bù diū xià nǐ! Rěn zhe!", "I won't leave you! Bear it!", "我不丢下你！忍着！"),
        ],
        "c_stay": [
            ("Yǒu wǒ ne. Fàngxīn.", "I'm here. Rest easy.", "有我呢。放心。"),
            ("Wèishēngbīng lái zhīqián, wǒ bù zǒu.", "I'm not going till the medic comes.", "卫生兵来之前，我不走。"),
        ],
        "c_smoke": [
            ("Yān qǐlái le! Chèn xiànzài chè!", "Smoke's up! Fall back now!", "烟起来了！趁现在撤！"),
            ("Jiè zhe yān wǎng hòu tuì!", "Back, under the smoke!", "借着烟往后退！"),
        ],
        "c_pair": [
            ("Wǒ yě qù!", "I'm coming too!", "我也去！"),
            ("Bié yī gè rén shàng! Wǒ gēn nǐ!", "Don't go alone! I'm with you!", "别一个人上！我跟你！"),
        ],
        "c_gun": [
            ("Jīqiāng bié tíng! Wǒ lái!", "Don't let the gun stop! I'll take it!", "机枪别停！我来！"),
            ("Shèshǒu dǎo le! Qiāng gěi wǒ!", "Gunner's down! Give me the gun!", "射手倒了！枪给我！"),
        ],
        "c_rally": [
            ("Bié ràng tā yī gè rén chōng!", "Don't let {him|her} charge alone!", "别让他一个人冲！"),
            ("Kànjiàn méiyǒu! Gēn shàng qù!", "See that! After {him|her}!", "看见没有！跟上去！"),
        ],
        "c_grudge": [
            ("Méi bànfǎ. Ná qù.", "Can't be helped. Take it.", "没办法。拿去。"),
            ("Jiù zhè yī huí. Gěi.", "Just this once. Here.", "就这一回。给。"),
        ],
        "c_shirk": [
            ("Tā de shì wǒ bù guǎn.", "{He|She}'s no affair of mine.", "他的事我不管。"),
            ("Jiào tā zhǎo bié rén qù.", "Let {him|her} ask someone else.", "叫他找别人去。"),
        ],
        "c_food": [
            ("Zhè kuài bǐng nǐ chī.", "You have this flatcake.", "这块饼你吃。"),
            ("Chī diǎn ba. Nǐ liǎnsè bù hǎo.", "Eat a bit. You look poorly.", "吃点吧。你脸色不好。"),
        ],
        "c_water": [
            ("Hē ba. Nǐ zuǐ dōu gān liè le.", "Drink. Your lips are cracked.", "喝吧。你嘴都干裂了。"),
            ("Shuǐ. Màn diǎn hē.", "Water. Drink it slowly.", "水。慢点喝。"),
        ],
        "c_wound": [
            ("Shāngkǒu gěi wǒ kàn kàn. Chóng bāo yīxià.", "Show me the wound. I'll rebind it.", "伤口给我看看。重包一下。"),
            ("Shèn xiě le. Huàn tiáo bēngdài.", "It's bleeding through. Change the bandage.", "渗血了。换条绷带。"),
        ],
        "c_dig": [
            ("Huàn wǒ. Qiāo ná lái.", "My turn. Hand me the spade.", "换我。锹拿来。"),
            ("Nǐ xiē zhe. Shèng xià de wǒ wā.", "You rest. I'll dig what's left.", "你歇着。剩下的我挖。"),
        ],
        "c_stag": [
            ("Nǐ xiān shuì. Wǒ xǐng zhe.", "You sleep first. I'll stay awake.", "你先睡。我醒着。"),
            ("Jīn yè de gǎng wǒ tì nǐ zhàn.", "I'll stand your watch tonight.", "今夜的岗我替你站。"),
        ],
        "c_wake": [
            ("Wèi, xǐng xǐng. Huàn bān le.", "Hey, wake up. Change over.", "喂，醒醒。换班了。"),
            ("Gāi nǐ le. Yī yè méi shì.", "Your turn. Quiet all night.", "该你了。一夜没事。"),
        ],
        "c_tip": [
            ("Chōu yān yòng shǒu wǔ zhe huǒ.", "Cup your hand round a lit smoke.", "抽烟用手捂着火。"),
            ("Bié zài yī gè dìfang dǎ liǎng qiāng.", "Never fire twice from one spot.", "别在一个地方打两枪。"),
        ],
        "c_story": [
            ("Tīng shuō le ma? Tā yī gè rén duān le jīqiāng.", "Heard? {He|She} took a machine gun by {himself|herself}.", "听说了吗？他一个人端了机枪。"),
            ("Tā bēi zhe shāngyuán pá huí lái de. Wǒ kànjiàn le.", "{He|She} crawled back with a wounded man on {him|her}. I saw.", "他背着伤员爬回来的。我看见了。"),
        ],
        "c_story_nick": [
            ("Quán lián dōu jiào tā {nick} le.", "The whole company calls {him|her} {nick} now.", "全连都叫他{nick}了。"),
            ("{nick}. Zhè míngzi qǐ de hǎo.", "{nick}. A good name for {him|her}.", "{nick}。这名字起得好。"),
        ],
        "c_shame": [
            ("Tā diū xià dìxiōng zìjǐ pǎo le.", "{He|She} left {his|her} brothers and ran.", "他丢下弟兄自己跑了。"),
            ("Wǒ bù gēn tā dūn yī gè kēng.", "I'll not share a hole with {him|her}.", "我不跟他蹲一个坑。"),
        ],
        "c_word": [
            ("Wǒ gēn liánzhǎng tí le nǐ.", "I mentioned you to the company commander.", "我跟连长提了你。"),
            ("Nǐ de míngzi wǒ bào shàng qù le.", "I've sent your name up.", "你的名字我报上去了。"),
        ],
        "c_suit": [
            ("Bù yào? Nà jiù suàn le.", "Don't want it? Never mind, then.", "不要？那就算了。"),
            ("Wǒ bù miǎnqiǎng nǐ.", "I won't press you.", "我不勉强你。"),
        ],
        "c_owe": [
            ("Jiù le wǒ yī huí. Xià huí wǒ huán nǐ.", "You saved me that time. Next time I repay it.", "救了我一回。下回我还你。"),
            ("Zhè fèn qíng wǒ yīdìng huán.", "I'll pay this back, be sure.", "这份情我一定还。"),
        ],
        "c_report": [
            ("Bàogào zhǎngguān, yǒu shì.", "Reporting, sir. Something to tell.", "报告长官，有事。"),
            ("Bàogào, shuō shuō bān lǐ de shì.", "Reporting. About the squad.", "报告，说说班里的事。"),
        ],
        "c_request": [
            ("Zhǎngguān, yǒu jiàn shì qiú nín.", "Sir, I've something to ask of you.", "长官，有件事求您。"),
            ("Néng bù néng shuō jù huà?", "May I say a word?", "能不能说句话？"),
        ],
        "c_wont": [
            ("{name} bù kěn qǐlái. Shuō shénme dōu méi yòng.", "{name} won't get up. Nothing I say is any use.", "{name}不肯起来。说什么都没用。"),
            ("{name} duǒ zài kēng lǐ bù chū lái.", "{name}'s in {his|her} hole and won't come out.", "{name}躲在坑里不出来。"),
        ],
        "c_newman": [
            ("Xīnbīng kū le.", "The new soldier's crying.", "新兵哭了。"),
            ("Xīn lái de xià de shuō bù chū huà.", "The new {man|girl}'s too frightened to speak.", "新来的吓得说不出话。"),
        ],
        "c_sentries": [
            ("Shàobīng dōu pài chū qù le.", "The sentries are all out.", "哨兵都派出去了。"),
            ("Liǎng chù fàng le shào. Méi qíngkuàng.", "Look-outs in two places. Nothing to report.", "两处放了哨。没情况。"),
        ],
        "c_done_it": [
            ("Yǐjīng bàn tuǒ le.", "It's already done.", "已经办妥了。"),
            ("Děng bù jí, wǒ xiān bàn le.", "It couldn't wait, so I saw to it.", "等不及，我先办了。"),
        ],
        "c_runner": [
            ("Tōngxùnyuán zài. Wǎng nǎr sòng?", "Runner here. Where do I take it?", "通讯员在。往哪儿送？"),
            ("Tōngxùnyuán, suíshí néng zǒu.", "Runner. Ready to go any time.", "通讯员，随时能走。"),
        ],
        "c_orderly": [
            ("Fàn lái le. Chèn rè chī.", "Food's here. Eat it hot.", "饭来了。趁热吃。"),
            ("Duōshǎo chī yī kǒu ba, zhǎngguān.", "Do eat a mouthful, sir.", "多少吃一口吧，长官。"),
        ],
        "c_signals": [
            ("Liánbù lái diànhuà.", "Company on the telephone.", "连部来电话。"),
            ("Yǒu mìnglìng sòng dào le.", "An order has come in.", "有命令送到了。"),
        ],
        "c_stripes_proud": [
            ("Shēng le! Wǒ liǎn shàng yě yǒu guāng.", "Promoted! It does me credit too.", "升了！我脸上也有光。"),
            ("Zǒngsuàn lún dào nǐ le. Gōngxǐ.", "Your turn at last. Good luck to you.", "总算轮到你了。恭喜。"),
        ],
        "c_stripes_cool": [
            ("Shēng guān le. Wǎnghòu duō zhàoyìng.", "Gone up, then. Look after us.", "升官了。往后多照应。"),
            ("Zuótiān hái shì xiōngdì, jīntiān shì bānzhǎng le.", "A brother yesterday, squad leader today.", "昨天还是兄弟，今天是班长了。"),
        ],
        "c_commission": [
            ("Gāi jiào nǐ páizhǎng le. Bù xíguàn.", "I'm to call you platoon leader. It doesn't come natural.", "该叫你排长了。不习惯。"),
            ("Dāng le guān, bié wàng le dìxiōngmen.", "An officer now. Don't forget the men.", "当了官，别忘了弟兄们。"),
        ],
        "c_checks": [
            ("Nǐ bān lǐ zěnme yàng?", "How's your squad?", "你班里怎么样？"),
            ("Yǒu shénme nánchu? Zhí shuō.", "Any trouble? Say it straight.", "有什么难处？直说。"),
        ],
        "c_advise": [
            ("Páizhǎng, wǒ duō jù zuǐ.", "Platoon leader, if I may put a word in.", "排长，我多句嘴。"),
            ("Páizhǎng, wǒ yǒu ge xiǎngfǎ.", "Platoon leader, I've a thought.", "排长，我有个想法。"),
            ("Páizhǎng, róng wǒ shuō yī jù.", "Platoon leader, allow me a word.", "排长，容我说一句。"),
        ],
        # ------------------------------------------------------------ needs
        "n_ask_food": [
            ("Yǒu chī de méiyǒu?", "Got anything to eat?", "有吃的没有？"),
            ("Fēn wǒ yī kǒu ba. È de zǒu bù dòng.", "Spare me a bite. Too hungry to walk.", "分我一口吧。饿得走不动。"),
            ("Wǒ cóng zuótiān jiù méi chī. Yǒu shèng de ma?", "Nothing since yesterday. Any left over?", "我从昨天就没吃。有剩的吗？"),
        ],
        "n_ask_water": [
            ("Gěi kǒu shuǐ hē xíng ma?", "Can you spare a mouthful of water?", "给口水喝行吗？"),
            ("Wǒ shuǐhú kōng le. Yún wǒ yīdiǎn.", "My canteen's empty. Spare me a little.", "我水壶空了。匀我一点。"),
            ("Sǎngzi mào yān le. Yǒu shuǐ ma?", "My throat's on fire. Any water?", "嗓子冒烟了。有水吗？"),
        ],
        "n_share": [
            ("Wǒ zhè fèn nǐ chī.", "You eat my share.", "我这份你吃。"),
            ("Wǒ bù è. Nǐ chī ba.", "I'm not hungry. You eat.", "我不饿。你吃吧。"),
            ("Bānzhǎng de kǒuliáng. Bié kèqi.", "Your squad leader's ration. Don't stand on ceremony.", "班长的口粮。别客气。"),
        ],
        "n_sleep": [
            ("Shuì qù. Nǐ zhàn zhe dōu dǎ dǔnr le.", "Go and sleep. You're nodding on your feet.", "睡去。你站着都打盹儿了。"),
            ("Tǎng xià. Zhè shì mìnglìng.", "Lie down. That's an order.", "躺下。这是命令。"),
            ("Mī yī huìr. Dào shíhou wǒ jiào nǐ.", "Shut your eyes a while. I'll call you.", "眯一会儿。到时候我叫你。"),
        ],
    },
}
