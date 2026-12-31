# M14 test build

This is a test build. We don't know yet how it runs on a real console. One tester ran M11 on a Saturn with a Fenrir: it
started and played, at about half speed, with faults in the intro. Our own checks of this version were all made in the
Ymir emulator or on a PC.

## New since M13

- **Fights run faster in our models of a console.** With a slow disc, the same fights take about 6 to 9 percent less time
  than on M13. With the figures we measured on a SAROO it is about 10 percent. We also fitted a model to our timer disc's
  figures from a real console with a 4 MB cartridge; there, all three fights we compared were faster too. The first
  two figures come from three pairs of teams on three stages, two of them played once per disc. These are models: on a
  real Saturn it can be more or less. At the emulator's normal disc speed we could not compare the two versions.
- **Two quick taps in the main menu both count.** On M13 the second one was usually lost with a slow disc. In our test
  all 24 pairs of taps worked.
- **START during a demo fight opens the main menu.** On M13 it could skip the menu and go straight to the character
  select, and fighters could then load later in that game.
- **CHANGE STAGE works when both players press A** one after the other. M13 confirmed the old stage at once.
- **No lost presses in our tests.** With a slow disc, M13 lost about 1 in 80 presses in the same tests; this version lost
  none of about 4,700. If you press very fast while the disc is slow, more of them come late than on M13.
- **No more blue squares in the opening film's ice stage.** On M13 they stood behind the row of fighters for up to 40
  fields in a row in the scene we filmed with a slow disc. In the same scene of this version there are none.
- **The wrong-coloured flash in the Mega Man and Venom demo should be gone.** On M13 their picture flashed up once more in
  wrong colours in 3 of 32 passes. In an hour of demos on this version it happened in none of 32; that can still be luck,
  with a chance of about 1 in 20.

## If you have an older disc

M14 is a new disc, not a patch. Please download the new builder and build the disc again. Files from two versions
don't work together.

## Televisions and consoles

Set to Europe (50 Hz) in the emulator, the game runs, about 17 % slower than at 60 Hz and with black bars above and
below the picture.

## Known faults

We found some of these on earlier test discs and didn't try each of them again on this version.

Speed and loading:

- Fights slow down while the game loads, in our tests for up to ten seconds at a time. On the Saturn with a Fenrir,
  M11 ran at about half speed.
- Big moves, above all team hypers, stutter the first time they are used in a fight.
- The screen stays black before a demo fight, up to about 10.5 seconds in the six demos we looked at. How long it takes
  depends on how many of the fighters have to be loaded.
- In the opening, the group picture with Spider-Man in front first shows wrong colours: for about 10 fields at normal
  drive speed, longer with a slow drive. M13 does this too.
- With a slow disc the VS card came about 0.8 seconds later than on M13 in our test. The fight itself did not start later.
- START while a demo fight is loading: the menu can take up to about 40 seconds. The game didn't crash there on
  earlier test discs.
- After MAIN MENU, EXIT TO MENU or START in a demo, the title takes 2 to 4 seconds. The PARENTAL ADVISORY page can
  stay up for part of that time.
- After RESTART the screen can stay black for up to about 0.8 seconds. If you restart just as a fight begins, the
  white flash can stand for up to 0.4 seconds first.
- When the disc is slow, presses made while the game stands can come up to several seconds late. If you press very fast,
  this happens more often than on M13. Hold the button a little longer, for example at CONTINUE.
- With a slow disc the game can stand still for up to about three seconds while it reads several small pieces.
- A practice replay can play back differently from what was recorded: a hit lands a little earlier or later, and the
  fight goes on differently from there. In our model of a SAROO this happened in seven of ten replays. M13 has this fault
  too. We know the cause and are working on it.
- In the demo with Strider and Wolverine against Venom and Zangief, two team hypers follow each other. The game slows
  to a crawl there, and the screen can stay white for about a second.

Music and voices:

- The music on the character select stops at the first pick. There is no music on the VS card, on the page with your
  next opponent, or when a second player joins.
- The voice that calls out a name can come up to about 0.7 seconds after the pick.
- The music of the win quote can start more than a second late. If you skip the quote quickly, or a second player
  joins during it, it may not play at all.
- When the disc is slow, the music can drop out in a fight for up to about two seconds. M11 does this too.
- With a slow disc, a new tune starts up to about four seconds later than in the arcade, for example at the start of a
  fight or in a team hyper.
- Once in a while the music can jump ahead by about four seconds, just after a tune has started. In one arcade run on a
  disc made with the builder this happened at 4 of 20 tunes; in the other runs we checked it did not happen. After the
  jump the music is right. By its code, M13 can do this too. We are testing a fix.
- In every third demo fight the music starts about 20 seconds late.
- In the demo fights, some sounds don't play, and there can be silent stretches.

Picture:

- In a team attack, one or both of the big half faces can still be missing or show as coloured squares. It depends on
  the two teams.
- In the bath house, the background behind these faces is black. The arcade has lightning there. In the mountains and
  on the city street, the stage can show for a moment between two flashes.
- In demos, single coloured squares can show for a moment, the stage can appear only in part at first, and black
  outlines of the fighters can stand for a moment at the end.
- Small pieces of the background can be missing for a moment at the start of a fight or during supers. In a super, the
  background can stay black for a moment.
- In Dr. Wily's lab, part of the background can be black or jump for about a quarter of a second at the start of a
  fight.
- In our model of a SAROO, some people in the background of the bath house appeared 1/30 of a second late at the start of a
  fight.
- In the bath house, a few onlookers can appear about a second late after a second player has joined.
- As the VS card ends, its colours can be wrong for an instant. Its background can break up for a single picture.
- ARCADE MODE chosen after START in a demo: pink and grey blocks can show for about a second.
- After you pick a fighter, parts of the small figure can be missing for a few seconds.
- After a fight, the big faces on the character select come later than the small ones. If both players choose at once,
  they may not come at all.
- If you skip the winner's quote very early, SELECT YOUR HEROES! or a name can be missing for a moment.
- When a second player joins during a fight, the screen is black for about two thirds of a second. The character
  select can then stand still briefly, run a little slowly, or show white faces or a small figure in pieces for a
  moment.
- In the opening's demo fight, a few wrong blocks can show in the ice stage.
- In several ice pictures of the opening film, the ground still has hard, straight edges, for example a white one
  low on the right. This does not depend on the speed of the disc drive. M13 looks worse there.
- When the demo picture of Mega Man and Venom ends, a black shape can cover its lower half for a moment. M13 does this
  too.
- In the credits, some pages come up to half a second late, and the CAPCOM logo on the last page can come a few
  seconds late.
- If you pause while the screen flashes white, the sky can stay black until you go on. In practice, a piece of the
  background can be wrong for one picture after RECORD or PLAY.

Other:

- On CachyOS and Arch, `play-cachyos.sh` of the M14 builder always says "There is no disc yet", even when the disc is
  finished. The disc is right. Run this once in the builder's folder, then start `play-cachyos.sh` again:
  `cp MvC-M14-disc/SHA256SUMS.txt MvC-M14-disc/SHA256SUMS`
- RESTART and CONTINUE against Onslaught's second form are hardly tested. We tried each once on an earlier test disc,
  and nothing was wrong.
- The helper roulette can now and then stop one place off from the arcade.
- In the Ymir emulator, the disc doesn't start with the old Japanese boot ROM 1.003. No other disc we tried starts
  there either. 1.01a (US), 1.01 (Japan) and 1.00 (Japan) work.

Not a fault: right after the MANUAL / EASY or speed panel opens, the game ignores the buttons for a third of a second.
The arcade does the same.

## What we tested

All of this ran in the Ymir emulator, played by a program, not by a person.

- One whole arcade game from switching on to GAME OVER: eight fights, the ending and the credits, no crash.
- The game's own demos for an hour: 95 demos, no crash.
- The matchup that once crashed the game: three long games with different random numbers reached it and played it to
  the end, no crash. A fourth ran out of disk space on our computer before it reached the matchup; it had not crashed.
- Button presses in fights: none of 2,502 lost at the normal disc speed, and none of 4,727 with a slow disc. Presses
  counted twice at the normal speed: 114 of 2,591, about 4 percent.
- The loading picture and the VS card, compared with M13 picture by picture for one pair of teams on one stage: the same,
  apart from small shifts in time and the late background people named above.
- A disc made with the builder: it starts with three boot ROMs (1.01a US, 1.01 Japan, 1.00 Japan), and one whole arcade
  game ran on it without a crash. The start noticed a damaged cartridge and damaged files.

Not tested: this version on a real Saturn, all special moves of all fighters, and every pair of fighters.

Older notes: [M13](M13_NOTES.md), [M11](M11_NOTES.md), [M10](M10_NOTES.md), [M9](M9_NOTES.md), [M8](M8_NOTES.md), [M7](M7_NOTES.md),
[M6](M6_NOTES.md), [M5](M5_NOTES.md), [M4](M4_NOTES.md), [M3](M3_NOTES.md)
