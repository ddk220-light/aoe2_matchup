# Narration script: Ethiopian men-at-arms build order (match 516981613)

**Status:** Second draft, 2026-11-29. The owner reviewed the first draft and asked for the changes applied here: villager numbers instead of clock times, no comparisons with what other players do, no villager numbers after the Feudal click, a livelier intro, emotion, and overlay callouts tied to each line. Voice it only once the owner has told the recording PC that this wording is approved.

This file is written by `tools/narration_table.py` from `data/narration_516981613.json`. Edit the JSON, then run the tool again.

## How it is written

- Before the Feudal click, every instruction is tied to a villager number. The viewer follows the villager count on the panel, the way a player follows the population count at the top of the screen.
- The Feudal click is the one checkpoint with a count and a time: 18 villagers, before the seven minute mark.
- After the Feudal click there are no villager numbers and no running totals. Say what to do and why, loosely.
- Never compare with what other players usually do. This game is the recipe.
- A coach talking to a friend: short sentences, some fun, no statistics.

Words in *[excited]*, *[surprised]* or *[serious]* mark the sentence that carries that emotion; in the JSON they are `{excited}...{/}` tags. Everything else is spoken plainly.

Game lines start when the game clock reaches the cue. The footage runs at the speed the game was played, 1.7 game seconds for each second of video.

On this map the two animals lured to the Town Center are elk (unit type 2737). They play the part boars play on other maps. Check the animal on screen before voicing G02, G04, G05, G07 and G11; if it is not an elk, change the word.

## Intro (over the intro sequence)

- **I1** Your opponent wants a nice, quiet opening. *[excited]* You are not going to give him one!
- **I2** Three militia walk across the map, turn into men-at-arms inside his base, and start hunting villagers. Behind them, you are already building archers.
- **I3** This is the Ethiopian men-at-arms opening. We'll follow one real high-level game, villager by villager, so you can copy it tonight.
- **I4** The build order is on the right. Watch the villager count, and I'll call out every move.

## During the game

| Line | Cue | Ends about | Spoken words | On-screen hint | The overlay points at | Based on |
|---|---|---|---|---|---|---|
| G01 | 0:02 | 0:17 | Three villagers, two houses. Two build the first one, the third builds the other. And queue villagers right away. The Town Center never stops. | 2 houses, queue villagers | Panel: `tc:villager:4`. Picture: House at [89, 58]; House at [89, 70] | Houses placed 0:04 by villagers 1+2 and by villager 3. First villagers paid 0:01. |
| G02 | 0:30 | 0:51 | Villagers one to six all go on sheep, right under the Town Center. Your scout circles the base to find more sheep, and the two elk. On this map, elk are your boars. | Villagers 1 to 6 on sheep | Panel: `tc:villager:5`, `tc:villager:6`, `villagers:food`. Picture: Sheep at [88, 64] | Villagers 1 to 6 start on sheep. The scout stays near the base until about 6:00. |
| G03 | 1:44 | 1:55 | Villager seven builds the lumber camp, right against the trees, and stays on wood. Eight and nine follow. | Villager 7: lumber camp | Panel: `tc:villager:7`, `elsewhere:building:Lumber Camp`, `tc:villager:8`, `tc:villager:9`. Picture: villager 7; Lumber camp at [95, 48] | Villager 7 is born 1:41 and places the lumber camp at 2:07. Villagers 8 and 9 start on wood. |
| G04 | 2:54 | 3:14 | Villager ten is your lure. Hit the first elk once and run home with it chasing you. When it arrives, everyone on sheep switches to the elk, and so does villager eleven. | Villager 10: lure the elk | Panel: `tc:villager:10`, `tc:villager:11`, `elsewhere:lure:1`. Picture: villager 10; Elk at [106.5, 64.5] | Villager 10 is born 2:56 and makes the first hit on elk 1 at 3:11. Six villagers switch from sheep at 3:10. Villager 11 starts on the elk. |
| G05 | 3:44 | 4:02 | Villager twelve drops a house on the way to the wood line. Skip this house and you get stuck on population. Thirteen and fourteen go back to the elk. | Villager 12: house, then wood | Panel: `tc:villager:12`, `elsewhere:building:House`, `tc:villager:13`, `tc:villager:14`. Picture: villager 12; House at [87, 56] | Villager 12 is born 3:46 and places a house at 3:52, then goes to wood. Population is 13 of 15 at 4:00. Villagers 13 and 14 start on the elk. |
| G06 | 4:58 | 5:13 | Villager fifteen is your gold miner. Mining camp first, then gold. Militia cost gold, and so does the upgrade that turns them into men-at-arms. | Villager 15: gold | Panel: `tc:villager:15`, `elsewhere:building:Mining Camp`, `villagers:gold`. Picture: villager 15; Mining camp at [107, 65] | Villager 15 is born 5:01 and places the mining camp at 5:07. |
| G07 | 5:16 | 5:31 | Second elk. Send one villager from under the Town Center to lure it, the same way. Sixteen and seventeen go straight onto it. | Second elk | Panel: `elsewhere:lure:2`, `tc:villager:16`, `tc:villager:17`. Picture: villager 6; Elk at [99.5, 45.5] | Villager 6 makes the first hit on elk 2 at 5:16; it dies at 5:44. Villagers 16 and 17 start on the elk. |
| G08 | 5:46 | 6:01 | After villager seventeen, it's Loom. Tougher villagers, for when the fighting starts. Then one more villager, number eighteen, and he goes to wood. | After villager 17: Loom | Panel: `tc:tech:Loom`, `tc:villager:18`. Picture: Loom at [88, 64] | Villager 17 is done at 5:51. Loom runs 5:51 to 6:16. Villager 18 trains 6:17 to 6:42 and starts on wood. |
| G09 | 6:18 | 6:29 | While eighteen is training, your gold miner walks over and builds the barracks. No barracks, no militia. | Barracks | Panel: `elsewhere:building:Barracks`. Picture: villager 15; Barracks at [91.5, 72.5] | Villager 15 leaves the gold and places the barracks at 6:24; it is finished at 7:16. |
| G10 | 6:44 | 7:02 | *[excited]* Eighteen villagers and five hundred food, so click Feudal Age! That's twelve on food, five on wood, and one on the barracks, all before the seven minute mark. | 18 villagers: click Feudal Age | Panel: `tc:age:Feudal Age`, `header:villagers`, `villagers:food`, `villagers:wood`. Picture: Feudal Age at [88, 64]. Stamp: FEUDAL AGE CLICK: 18 VILLAGERS | Feudal Age paid at 6:51 with 18 villagers: 12 on food, 5 on wood, 1 building. |
| G11 | 7:04 | 7:19 | The elk is nearly finished, so start shifting villagers. A few onto wood, one back onto gold. The rest clean up the sheep. | Shift villagers to wood and gold | Panel: `elsewhere:move:7:00`, `elsewhere:move:7:10`, `villagers:wood`, `villagers:gold`. Picture: villager 2; villager 17; villager 11 | Moves: 2 food to wood at 7:00, 1 food to gold at 7:10, 1 food to wood at 7:40. On reaching Feudal: 8 wood, 8 sheep, 2 gold. |
| G12 | 7:24 | 7:35 | The barracks is done. *[excited]* Three militia, one after another! And a couple of houses, so they have room. | 3 militia | Panel: `elsewhere:unit:Militia`, `elsewhere:building:House`. Picture: 3 militia at [91.5, 72.5]; Houses at [95, 74.5] | Militia paid 7:21, 7:22 and 8:01; out at 7:42, 8:03 and 8:24. Houses placed 7:08 and 7:32. |
| G13 | 8:26 | 8:42 | *[excited]* All three are out, so send them now! Don't wait for Feudal Age. You want them walking into his base just as you age up. | Send them now | Panel: `elsewhere:army:set_off`. Picture: Militia | The group sets off at 8:30 and is within 25 tiles of the enemy Town Center at 9:15. Feudal Age is reached at 9:01. |
| G14 | 9:01 | 9:19 | Feudal Age, and here comes the Ethiopian bonus. Free food and free gold, every time you age up. Spend it straight away, on the men-at-arms upgrade and Double-Bit Axe. | Spend the bonus: 2 upgrades | Panel: `header:age`, `elsewhere:tech:Man-at-Arms`, `elsewhere:tech:Double-Bit Axe`. Picture: Man-at-Arms at [91.5, 72.5]; Double-Bit Axe at [95, 48]. Stamp: FEUDAL AGE | Feudal Age reached 9:01. Age bonus of 100 food and 100 gold. Both upgrades paid at 9:05. |
| G15 | 9:22 | 9:38 | Two villagers come off the sheep and build the archery range. That's the whole idea. The range goes up while your men-at-arms keep him busy. | Archery range | Panel: `elsewhere:building:Archery Range`. Picture: Archery range at [76.5, 56.5] | Range placed 9:15 by two villagers from the sheep, finished 10:02. |
| G16 | 9:40 | 9:51 | *[serious]* Now go for villagers, not walls. Every villager you chase off a resource is paying for this attack. | Villagers, not walls | Panel: `elsewhere:army:arrived`. Picture: Men-at-arms | First hit on a villager at 9:42, at the enemy mill and berries. |
| G17 | 9:53 | 10:06 | *[excited]* And there's the first kill! The upgrade landed while they were already inside his base. That's the timing you want. | First kill | Panel: `elsewhere:army:kill:1`, `elsewhere:tech:Man-at-Arms`. Picture: Kill at [23, 62] | First villager kill 9:52. Man-at-Arms upgrade done 9:45; the group arrived 9:15. |
| G18 | 10:10 | 10:27 | Back home, the range is finished. Start making archers, and don't stop. A new villager builds the mill, and the two range builders move onto berries. | Archers nonstop, mill, berries | Panel: `elsewhere:unit:Archer`, `elsewhere:building:Mill`, `elsewhere:move:10:10`. Picture: Archers at [76.5, 56.5]; Mill at [96, 53] | Range finished 10:02, first archer paid 10:09. Mill placed 10:03. The two range builders are on berries from 10:10. |
| G19 | 10:40 | 10:55 | *[excited]* A second kill, on his wood line! *[serious]* But stay out of Town Center range. Those arrows are about to cost you a man-at-arms. | Stay out of Town Center range | Panel: `elsewhere:army:kill:2`. Picture: Kill at [12.4, 40.9]; Town Center arrows at [26, 49] | Second villager kill 10:39 next to the enemy lumber camp. One man-at-arms dies to the Town Center at 10:55. |
| G20 | 11:18 | 11:36 | Fletching at the blacksmith, for more range and more damage. The sheep are gone, so the first farms go down, and the last shepherds move to farms and gold. | Fletching, first farms | Panel: `elsewhere:tech:Fletching`, `elsewhere:farms`, `villagers:food`, `villagers:gold`. Picture: Fletching at [87.5, 47.5]; Farms at [91.5, 63] | Fletching paid 11:18. Two farms placed 11:25. Between 11:40 and 12:05 the six villagers on sheep go to farms, gold and wood. |
| G21 | 12:00 | 12:17 | Quick economy check. About half your villagers on wood, the rest split between gold and food. Archers eat gold, farms eat wood, and you need both. | Half on wood, the rest on gold and food | Panel: `villagers:wood`, `villagers:gold`, `villagers:food` | At 12:00: 25 villagers, 11 wood, 6 gold, 6 food, 2 building. |
| G22 | 12:24 | 12:37 | From here, keep adding farms, a couple every minute. And keep that Town Center working. Villagers are what win this build. | More farms, Town Center never idle | Panel: `elsewhere:farms`, `tc:current`. Picture: Farms at [87, 62] | Farms: 1 at 12:00, 4 at 13:00, 5 at 14:00, 7 at 15:00, 9 at 16:00. |
| G23 | 13:18 | 13:35 | *[serious]* The last two men-at-arms finally go down. They took two villagers with them and kept him busy for four minutes. That's a trade you take every time. | 2 kills, 4 minutes of pressure | Panel: `elsewhere:army:deaths`. Picture: Men-at-arms | Arrived 9:15. Kills at 9:52 and 10:39. Deaths at 13:16 and 13:23. |
| G24 | 14:00 | 14:20 | The first few archers went in to help, and they are not coming back. Don't feed a fight you're losing. Keep the next ones at home and let the numbers build. | Keep the archers home | Panel: `archers`. Picture: Archers stay here at [72, 60] | Archers 1 to 4 die in the enemy base between 13:36 and 15:16. Archers 5 to 10 stay near the home base. |
| G25 | 14:50 | 15:00 | A second archery range, and a palisade wall on the open side. More archers, fewer surprises. | Second range, walls | Panel: `elsewhere:building:Archery Range`, `elsewhere:walls`. Picture: Second range at [86.5, 71.5]; Palisade wall at [109, 75.5] | Second range placed 14:48. Palisade wall placed 14:51. |
| G26 | 15:50 | 16:01 | Both ranges are running now. Keep them busy. Every gap in production is an archer you don't have. | Keep both ranges busy | Panel: `archers`, `elsewhere:unit:Archer`. Picture: Range at [76.5, 56.5]; Range at [86.5, 71.5] | Second range finished 15:48. |
| G27 | 16:27 | 16:42 | *[excited]* And that's the tenth archer out of the range! A full farm economy behind them, and not one villager lost. Castle Age is next. | 10 archers, no villagers lost | Panel: `archers`, `header:villagers`. Picture: Archer 10 at [76.5, 56.5]. Stamp: 10 ARCHERS | Tenth range unit out at 16:31. At 16:30: 34 villagers, 9 farms, 0 villagers lost. Castle Age paid 17:10. |

## Ending (after the game footage)

- **O1** That's the whole opening. Eighteen villagers, click Feudal. Three militia across the map. Range up, archers out, and never stop making villagers.
- **O2** *[excited]* Now go and try it in your next game!
- **O3** And stay tuned for more hints. What to do after the attack, when to add skirmishers or scouts, and when to go for Castle Age.

## Checks

- 27 game lines, 650 words: about 250 seconds of speech over about 581 seconds of footage (43% of the time).
- Intro: 76 words, about 29 seconds. Ending: 56 words, about 22 seconds.
- Checked: no line runs into the next at 2.6 words per second; emotion tags are well formed; no comparison with other players; no villager number after the Feudal click; no colon, semicolon or ellipsis in spoken text.
- Problems found: none.
