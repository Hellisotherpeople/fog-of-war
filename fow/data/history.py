"""The historical places a sector may hold, and what happened there.

Kept factual and plain, and kept to what the battle's ground can honestly carry.  A site is a
landmark: a burnt village, a ravine, a ruin, a stone marker.  Looking at the marker shows the note.
Germany is named where German troops did the killing, and the Waffen-SS is named where it was theirs -
without turning the game into a museum label.
"""
from __future__ import annotations

SITES = {
    "bocage44": [dict(name="the burnt village of Oradour", kind="burnt_village", weight=2.0,
                      note="On 10 June 1944 men of the SS division Das Reich drove the people of Oradour-sur-Glane "
                           "into the church and the barns and killed 642 of them, nearly the whole village. It was "
                           "never rebuilt; the walls were left standing as they fell.")],
    "barbarossa41": [dict(name="the ravine at Babi Yar", kind="ravine", weight=1.5,
                          note="On 29 and 30 September 1941 SS and police shot 33,771 Jews of Kiev in this ravine "
                               "in two days, at the edge of the city. The ground went on being used for mass "
                               "shootings for another two years.")],
    "moscow41": [dict(name="the village of Petrishchevo", kind="marker_village", weight=1.2,
                      note="In November 1941 the partisans burned the German sheds and stables here. The Germans "
                           "caught an eighteen-year-old saboteur, Zoya Kosmodemyanskaya, tortured her, and hanged "
                           "her in the square. She was made a Hero of the Soviet Union.")],
    "stalingrad42": [dict(name="Pavlov's House", kind="ruin_marker", weight=1.2,
                          note="A four-storey flats block held for fifty-eight days by Sergeant Yakov Pavlov's "
                               "small group. The defenders broke through the wall to the Volga and were supplied "
                               "across it. The building was rebuilt after the war; the ridge of rubble that ran "
                               "behind it was called the 'Railwaymen's House' for the men who died there.")],
    "berlin45": [dict(name="the Reichstag", kind="great_ruin", weight=1.5,
                      note="The old parliament building: burned out in 1933, and stormed on 30 April 1945. Men of "
                           "the Red Army fought from room to room for days and raised the red flag over the "
                           "dome, while the fighting went on in the streets below.")],
    "kohima44": [dict(name="the garrison hill cemetery", kind="cemetery_marker", weight=1.2,
                      note="On the tennis court below the deputy commissioner's bungalow the 2nd Division held "
                           "out until relieved in April 1944. The dead of both armies were buried on the slope "
                           "beside it; the stone cross there carries the Kohima Epitaph.")],
    "poland39": [dict(name="the September memorial", kind="marker_village", weight=1.0,
                      note="The first campaign was over in five weeks. The stone lists men killed in the fighting "
                           "of 1939; by 1944 another list would have been needed.")],
    "france40": [dict(name="the Meuse crossing at Gaulier", kind="marker_village", weight=1.2,
                      note="On 13 May 1940 German assault pioneers paddled across the Meuse below the Marfée "
                           "heights in rubber boats after five hours of dive-bombing. By dusk the pontoon "
                           "bridge was going in and the French front at Sedan had torn open.")],
    "crete41": [dict(name="the slope of Hill 107", kind="ruin_marker", weight=1.3,
                     note="From this olive ridge the 22nd New Zealand Battalion looked down on Maleme airfield "
                          "through 20 May 1941. When their companies pulled back in the dark, German Ju 52 "
                          "transports began landing under shellfire the next afternoon.")],
    "alamein42": [dict(name="Kidney Ridge", kind="cemetery_marker", weight=1.2,
                       note="Not a ridge at all - a shallow depression on the maps that everyone fought over for "
                            "ten days in October 1942. Burnt-out tanks and white tape lanes marked the paths "
                            "lifted by hand through Rommel's minefields.")],
    "uranus42": [dict(name="the Kalach bridge approach", kind="marker_village", weight=1.2,
                      note="Before dawn on 22 November 1942 a Soviet forward detachment drove up with its "
                           "headlights on and took the Don bridge intact. A day later the northern and southern "
                           "pincers met near Sovetsky, closing the ring around Sixth Army.")],
    "guadalcanal42": [dict(name="the knoll on Edson's Ridge", kind="cemetery_marker", weight=1.3,
                           note="On the nights of 12 to 14 September 1942 Kawaguchi's brigade came up the grass "
                                "spine toward Henderson Field. Raiders and paratroopers held the last knoll with "
                                "grenades and bayonets a thousand yards from the strip.")],
    "tunisia43": [dict(name="the Kasserine defile", kind="ruin_marker", weight=1.2,
                       note="In February 1943 the narrow gap through the Dorsale filled with abandoned half-tracks "
                            "and wet red mud. American troops learned in a single week what experienced "
                            "German panzer battalions did to an uncoordinated line.")],
    "kursk43": [dict(name="Ponyri railway station", kind="great_ruin", weight=1.4,
                     note="The brick station, the water tower and the tractor depot changed hands day after day "
                          "in July 1943. Model's northern pincer burned itself out here against mines, dug-in "
                          "anti-tank guns and counterattacks.")],
    "sicily43": [dict(name="Biazza Ridge", kind="marker_village", weight=1.2,
                      note="On 11 July 1943 tanks of the Hermann Göring Division rolled down toward the Gela "
                           "beaches until paratroopers, rangers and naval gunfire from offshore cruisers stopped "
                           "them along this low stone ridge.")],
    "cassino44": [dict(name="the ruined abbey of Monte Cassino", kind="great_ruin", weight=1.5,
                       note="Founded in 529 and reduced to white limestone rubble by Allied bombers on 15 February "
                            "1944. German paratroopers moved into the ruins afterwards and held the slopes "
                            "against four assaults until Polish troops raised their flag in May.")],
    "normandy_airborne44": [dict(name="the church square of Sainte-Mère-Église", kind="marker_village", weight=1.3,
                                 note="A house burned beside the square in the early hours of 6 June 1944, lighting "
                                      "the paratroopers drifting down over the roofs. By dawn the 82nd Airborne "
                                      "held the crossroads on the road from Utah Beach.")],
    "omaha44": [dict(name="the Vierville draw", kind="ruin_marker", weight=1.4,
                     note="Widerstandsnest 72 covered the D-1 exit off Dog Green on the morning of 6 June 1944. "
                          "Men of the 116th Infantry and 2nd Rangers crawled up the shingle and the bluffs "
                          "under grazing fire to silence the casemate from behind.")],
    "arnhem44": [dict(name="the north ramp of Arnhem bridge", kind="great_ruin", weight=1.4,
                      note="Lieutenant-Colonel John Frost's 2nd Parachute Battalion held the houses round the "
                           "north end of the road bridge from 17 to 21 September 1944. By the fourth morning "
                           "the buildings were burning, the cellars were full of wounded and the ammunition was gone.")],
    "hurtgen44": [dict(name="the Kall Trail bridge", kind="ravine", weight=1.3,
                       note="A narrow logging track dropping into the Kall gorge where Shermans threw tracks on "
                            "the rock shelves and tree-bursts stripped the spruce. Wounded men were carried back "
                            "up the mud track under mortar fire for weeks.")],
    "bastogne44": [dict(name="the Foy crossroads", kind="marker_village", weight=1.3,
                       note="In late December 1944 the snow foxholes around the perimeter faced open fields and "
                            "grey pines. Surrounded for a week without winter coats, the 101st Airborne and "
                            "attached armour held the road net until Patton's tanks broke through from the south.")],
    "iwojima45": [dict(name="the foot of Mount Suribachi", kind="ruin_marker", weight=1.4,
                       note="Soft black volcanic ash that swallowed boots and vehicles, overlooked by concrete "
                            "pillboxes cut into the volcano. It took four days of flamethrowers and demolition "
                            "charges to reach the rim on 23 February 1945.")],
    "changsha41": [dict(name="the Miluo river crossing", kind="marker_village", weight=1.2,
                        note="In September 1941 Chinese divisions broke up the roads into flooded ditches and "
                             "waited along the river banks while Japanese columns outran their supply trains "
                             "in the hills north of Changsha.")],
    "karelia44": [dict(name="the Portinhoikka crossroads", kind="cemetery_marker", weight=1.3,
                       note="In late June 1944 Finnish artillery massed twenty-one battalions' fire onto a few "
                            "square kilometres of pine forest and swamp at Tali-Ihantala, halting the Soviet "
                            "breakthrough across the Karelian Isthmus.")],
    "don43": [dict(name="the Rossosh railhead", kind="marker_village", weight=1.2,
                   note="In thirty-below January frost in 1943 Soviet tank corps drove straight into the "
                        "headquarters and supply yards behind the Don front, leaving the Hungarian and Italian "
                        "columns to march west through the snow.")],
    "okinawa45": [dict(name="the walls of Shuri Castle", kind="great_ruin", weight=1.4,
                       note="The ancient stone seat of the Ryukyu kings sat above the Japanese Thirty-Second Army's "
                            "tunnelled headquarters. By late May 1945 battleship shells and monsoon rain had "
                            "turned the approaches into waist-deep clay.")],
}
