# M15 test build

This is a test build. We don't know yet how it runs on a real console. One tester ran M11 on a Saturn with a Fenrir:
it started and played, at about half speed, with faults in the intro. Our own checks of this version were all made in
the Ymir emulator or on a PC.

## New since M14

- **Fights run faster in our models of a console.** With the figures we measured on a SAROO, the same fights take 6 to
  8 percent less time than on M14, in all eight fights we compared. They were three pairs of teams on three stages,
  six of the eight with the same teams on one stage. With a slow disc it is 3 to 6 percent in three fights.
- **How:** for each piece of a picture, the program now first looks in the file that held the previous piece. And it
  reads small table entries from the cartridge one by one instead of a whole block: on two real consoles, our timer
  disc measured about 58 clocks for one such read and about 213 for a block. The gain for a fight is still a model's
  figure: on a real Saturn it can be more or less.
- **The music should no longer jump ahead at the start of a tune.** On M14 it could jump by about four seconds. We
  forced the fault ten times in the emulator: on this version it did not come once, without the fix it came all ten
  times.
- **A practice replay plays back what you recorded.** In our model of a SAROO, three of three replays shortly before
  this version, and ten of ten on an earlier build with the same change, were equal to the recording at every step. On
  M14, seven of ten went on differently.
- **The big half faces in the first demo fight** were whole in every team attack we filmed, with a slow disc and with
  the figures measured on a SAROO. On M14 both could be missing for the whole attack. The game now loads them on the
  dark page before that fight.
- **The letters V and S no longer stay in the picture** when somebody skips the VS card while it is still moving. That
  works for player 1, for player 2 and for one player alone on side 2.
- **The group picture in the opening** came in its right colours in our film with a slow disc. On M14 wrong ones stood
  there for about a second.
- **On CachyOS and Arch, `play-cachyos.sh` finds the finished disc again.** On M13 and M14 it always said that there
  was no disc yet.

## If you have an older disc

M15 is a new disc, not a patch. Please download the new builder and build the disc again. Files from two versions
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
- The screen stays black before each demo fight while the game loads. In our emulator tests that was about 9 and a
  half seconds at most on a drive without delay. With a slow drive it was up to about 17 seconds before the fight on
  the stage with the floating rocks, and M14 took about as long in the same test. If you press START while the screen
  is black, it can take longer: about 23 seconds in that test, 21 on M14. In one round M15 was about 2 seconds slower
  than M14, because it now loads the big faces of the team attack before the fight.
- With a slow disc the screen can stay black for up to about two seconds before the group picture in the opening. M14
  showed wrong colours or a still picture there.
- With a slow disc the VS card came about 0.8 seconds later on M14 than on M13. We expect the same here.
- START while a demo fight is loading: the menu can take up to about 40 seconds. The game didn't crash there on
  earlier test discs.
- After MAIN MENU, EXIT TO MENU or START in a demo, the title takes 2 to 4 seconds. The PARENTAL ADVISORY page can
  stay up for part of that time.
- After RESTART the screen can stay black for up to about 0.8 seconds. If you restart just as a fight begins, the
  white flash can stand for up to 0.4 seconds first.
- When the disc is slow, presses made while the game stands can come up to several seconds late. If you press very
  fast, this happens more often than it did on M13. Hold the button a little longer, for example at CONTINUE.
- With a slow disc, a fight can stand still for up to about three seconds when several moves are used for the first
  time and their data has to come from the disc. M14 does the same. In one fight we compared, M15 was about 4 percent
  faster in all, but pauses of half a second or more came a little more often (47 against 39). With the figures
  measured on a SAROO, the longest one took less than half a second in our model.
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
- In every third demo fight the music starts about 20 seconds late.
- In the demo fights, some sounds don't play, and there can be silent stretches.

Picture:

- In a team attack, one or both of the big half faces can still be missing or show as coloured squares. It depends on
  the two teams, and it happens more often near the end of a match, when a team has little life left. We found that
  second part after this version was published; the next version should have a cure.
- In the bath house, the background behind these faces is partly black, and partly the stage itself. The arcade has
  lightning and a coloured scene there. In the mountains and on the city street, the stage can show for a moment
  between two flashes.
- In the bath house, the men on the bench vanish during a team super. If the camera moves up or down meanwhile, the
  back wall doesn't follow: the standing man can hang in front of the ceiling, and pieces of the wall can stay behind
  the window and the floor until the super ends. We found this after this version was published. In the arcade, a
  coloured scene hides the stage at that moment.
- After START in a demo with a slow disc, a red area can stand for a moment before the title comes, and the title and
  the main menu can appear without the game's logo for some seconds. The menu works. M14 does this too.
- With a slow disc, the short black moment before the background of a big super can stand for about half a second
  while the game loads. The arcade shows the same picture for a single frame.
- With a slow disc, a partner who comes in early in a demo fight can be only a shadow for some seconds, until his data
  is loaded. M13 does this too. In the fights you play yourself, the game loads all four fighters first.
- In demos, single coloured squares can show for a moment, the stage can appear only in part at first, and black
  outlines of the fighters can stand for a moment at the end.
- Small pieces of the background can be missing for a moment at the start of a fight or during supers. In a super, the
  background can stay black for a moment.
- In Dr. Wily's lab, part of the background can be black or jump for about a quarter of a second at the start of a
  fight.
- In our model of a SAROO, some people in the background of the bath house appeared 1/30 of a second late at the start
  of a fight.
- In the bath house, a few onlookers can appear about a second late after a second player has joined.
- As the VS card ends, its colours can be wrong for an instant. Its background can break up for a single picture.
- ARCADE MODE chosen after START in a demo: pink and grey blocks can show for about a second.
- With a slow disc, black bars can stand beside the character grid for up to about two seconds before the mode panel
  appears. M14 does this too.
- After you pick a fighter, parts of the small figure can be missing for a few seconds.
- After a fight, the big faces on the character select come later than the small ones. If both players choose at once,
  they may not come at all.
- If you skip the winner's quote very early, SELECT YOUR HEROES! or a name can be missing for a moment.
- When a second player joins during a fight, the screen is black for about two thirds of a second. The character
  select can then stand still briefly, run a little slowly, or show white faces or a small figure in pieces for a
  moment.
- In the opening's demo fight, a few wrong blocks can show in the ice stage.
- In several ice pictures of the opening film, the ground still has hard, straight edges, for example a white one low
  on the right. This does not depend on the speed of the disc drive. M13 looks worse there.
- When the demo picture of Mega Man and Venom ends, a black shape can cover its lower half for a moment. M13 does this
  too.
- In the credits, some pages come up to half a second late, and the CAPCOM logo on the last page can come a few
  seconds late.
- If you pause while the screen flashes white, the sky can stay black until you go on. In practice, a piece of the
  background can be wrong for one picture after RECORD or PLAY.

Other:

- RESTART and CONTINUE against Onslaught's second form are hardly tested. We tried each once on an earlier test disc,
  and nothing was wrong.
- The helper roulette can now and then stop one place off from the arcade.
- In the Ymir emulator, the disc doesn't start with the old Japanese boot ROM 1.003. No other disc we tried starts
  there either. 1.01a (US), 1.01 (Japan) and 1.00 (Japan) work.

Not a fault: the main menu takes a button only once its text can be seen. If you press earlier, while the screen is
still dark, let go and press again.

Not a fault: right after the MANUAL / EASY or speed panel opens, the game ignores the buttons for a third of a second.
The arcade does the same.

## What we tested

All of this ran in the Ymir emulator or on a PC, played by a program, not by a person.

- One whole arcade game from switching on to GAME OVER, on a disc made with the builder: eight fights, the ending and
  the credits, no crash. We recorded its sound: 22 pieces of music, and none of them jumped.
- The game's own demos for an hour: 95 demos, no crash.
- The matchup that once crashed the game: two long games on this version reached it and played it to the end, no
  crash. One of them was still running when this version was published and ended afterwards. A game on the test disc
  just before it, which differs only in how the demos load the big half faces, played it to the end too. Another long
  game on that disc met the two fighters twice, but the move that once crashed the game never came, so it proves
  nothing.
- Button presses in fights with a slow disc: none of 2,492 lost in one run; 54 came more than two seconds late.
- 15 supers one after the other: 14 came, with no piece of a picture missing. One of Wolverine's didn't come; it
  didn't on M14 either.
- A team hyper of Zangief and Strider, three times in one fight, and one with another partner, three times too:
  nothing missing. The hyper with the two half faces that meet in the middle came once, early in a fight, and both
  faces were whole. Later in that fight it did not come, so we could not look at it there.
- Helpers called again and again, and compared with the files on the disc: no wrong data in a fight.
- START during the first three demos with a slow disc: the menu, the character select and the next fight came every
  time.
- Set to Europe (50 Hz): start, character select and one fight, no crash.
- The builder made the whole disc from nothing on Windows and on Linux, and both times it was exactly M15. The start
  script for CachyOS found the disc; the emulator itself was not started on Linux.
- The program that starts the disc is the same as on M14, byte for byte. There we saw it start with three boot ROMs
  (1.01a US, 1.01 Japan, 1.00 Japan) and notice a damaged cartridge and damaged files. We didn't repeat those starts.

Not tested: this version on a real Saturn, all special moves of all fighters, and every pair of fighters.

Older notes: [M14](M14_NOTES.md), [M13](M13_NOTES.md), [M11](M11_NOTES.md), [M10](M10_NOTES.md), [M9](M9_NOTES.md),
[M8](M8_NOTES.md), [M7](M7_NOTES.md), [M6](M6_NOTES.md), [M5](M5_NOTES.md), [M4](M4_NOTES.md), [M3](M3_NOTES.md)
