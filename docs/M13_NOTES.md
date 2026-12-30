# M13 test build

This is a test build. One tester ran M11 on a Saturn with a Fenrir: it starts and plays, at about half speed, with
faults in the intro. The same tester also tried it on a Saturn with a SAROO. We don't know yet how this version runs
on a real console. Our own checks were all made in the Ymir emulator or on a PC.

M12 was never released.

## New since M11

- **The opening's fire scene is drawn whole.** On M11 with a slow disc in our emulator it was scrambled, as in the
  tester's video. Spider-Man's hand still shows a broken background for one or two fields when it appears, then the
  picture is whole. M11 does the same.
- **The character select usually appears in one go.** Names and small figures come up together. On M11 they came in
  one after the other. In one of four starts with a slow disc, the two big faces came about four seconds later than
  the rest.
- **Shorter start when the disc is slow.** The game leaves out empty parts of its start files. With a slow drive in
  our emulator, it begins about 10 seconds sooner.
- **START works sooner in the opening when the disc is slow.** If you press START on one of the still pages (QSound,
  the FBI page, the warning, the rights), the menu comes about 2 to 3.5 seconds sooner than on M11 when the disc is
  slow, and the complete character select about 4 to 9 seconds sooner (measured in our slowed-down emulator).
- **Fights run better when the disc is slow.** In our emulator model with a slow disc, the same fights take about 15
  percent (10 to 18 percent, depending on the fight) less time than on M11. On a real Saturn expect less: in our
  closer model of a console the gain was about 9 percent in one fight with a slow disc, and none in one fight with a
  SAROO. The slow disc is a model that we fitted to one video of a Saturn with a Fenrir. At the emulator's normal disc
  speed there is no gain: fights run about as fast as on M11.
- **The fight comes sooner when the disc is slow.** With a slow drive in our emulator, the time from choosing the
  helpers to the start of the fight was about 1 to 4 seconds shorter than on M11.
- **No black background after the last blow.** On M11 the far background could turn black for up to about half a
  second when the disc was slow. In four knock-outs that we filmed with a slow disc in the emulator, this no longer
  happened.
- **Big faces in team attacks.** In the city street demo, the two half faces that fill the screen are whole for both
  teams, and you see the arcade's space scene behind the attack. In our tests of this version we looked at this stage
  only.
- **No damaged pieces in the music.** M11 loaded the next background into the same memory where a short piece of the
  music was waiting, so that piece could be damaged. We saw damaged pieces on later test discs, not on M11 itself. The
  two are apart now. In our checks of this version, every piece was right.
- **Demos wait for their fighters.** In the game's own demos you no longer see a stage without anybody on it. The
  screen stays black until both teams are loaded. The black lasts longer than before: up to 8.4 seconds in the six
  demos that we looked at.
- **Zangief is back** in the city street demo during Venom's team attack. On M11 he could be missing for up to 9
  seconds.
- **Better with disc errors.** If the drive delivers only part of the data, the game reads on from the right place. On
  M11, one such error could leave a fighter invisible for a whole fight. A program part that arrives damaged is read
  again, up to three times. If it stays damaged, the game stops with an error page. We tested this only with errors we
  made ourselves: six of six short reads were made good, and two of four wrong words in a program part. The other two
  wrong words did not come about in the test.
- **A clear page if the start fails.** The start checks its four big files. If one is wrong, you get a calm grey page
  with a number. The screen no longer flashes red.

Much of this is meant for consoles where every read from the disc takes long. We measured it in an emulator that we
slowed down to match a video of M11 on a real Saturn. Whether it helps as much on a real console, we don't know yet.
That is what we'd like you to tell us.

## If you have an older disc

M13 is a new disc, not a patch. Please download the new builder and build the disc again. Files from two versions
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
- The screen stays black for several seconds before a demo fight.
- START pressed during a demo fight can skip the main menu and go straight to the arcade character select. Fighters
  can then load later in that game. Press START on the title screen instead.
- With a slow disc drive, the second of two quick taps in the main menu can be lost; press again.
- In the opening, the group picture with Spider-Man in front first shows wrong colours: for about 10 fields at normal
  drive speed, longer with a slow drive. M11 does this too.
  This can happen more often than on M11.
- START while a demo fight is loading: the menu can take up to about 40 seconds. The game didn't crash there on
  earlier test discs.
- After MAIN MENU, EXIT TO MENU or START in a demo, the title takes 2 to 4 seconds. The PARENTAL ADVISORY page can
  stay up for part of that time.
- After RESTART the screen can stay black for up to about 0.8 seconds. If you restart just as a fight begins, the
  white flash can stand for up to 0.4 seconds first.
- When the disc is slow, presses made while the game stands can be lost or come up to several seconds late, as on M11.
  This can happen in normal play. In our test this version lost fewer. Hold the button a little longer, for example at
  CONTINUE.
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
  the two teams.
- In the bath house, the background behind these faces is black. The arcade has lightning there. In the mountains and
  on the city street, the stage can show for a moment between two flashes.
- In demos, single coloured squares can show for a moment, the stage can appear only in part at first, and black
  outlines of the fighters can stand for a moment at the end.
- Small pieces of the background can be missing for a moment at the start of a fight or during supers. In a super, the
  background can stay black for a moment.
- In Dr. Wily's lab, part of the background can be black or jump for about a quarter of a second at the start of a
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
- In the opening film, in the row of fighters on the ice stage, blue squares and a white block can stand in the
  background. With a slow drive in our emulator we saw them for up to a second. The fighters themselves are whole. M11
  shows them too.
- In the short demo with Mega Man and Venom, their picture can flash up once more in wrong colours, for about a
  thirtieth of a second, before the ice stage.
- In the credits, some pages come up to half a second late, and the CAPCOM logo on the last page can come a few
  seconds late.
- If you pause while the screen flashes white, the sky can stay black until you go on. In practice, a piece of the
  background can be wrong for one picture after RECORD or PLAY.

Other:

- CHANGE STAGE: only one player confirms, then choose with left and right. If both players press A one after the
  other, the old stage is confirmed at once. M11 does this too.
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
- The game's own demos for an hour: 94 demos, no crash, and no gap in the music.
- The matchup that once crashed the game: three long games with different random numbers reached it and played it to
  the end, no crash.
- The CD music compared with the tracks on the disc: 16 of 16 pieces right.
- Button presses in fights at the normal disc speed: none of 2,500 lost. With a slow disc some were lost, fewer than
  on M11 in this test. Presses counted twice: 144 of 2,582, about 6 percent.
- A disc made with the builder: it starts with three boot ROMs (1.01a US, 1.01 Japan, 1.00 Japan), and one whole
  arcade game ran on it without a crash. The start noticed a damaged cartridge and a damaged file.

Not tested: this version on a real Saturn, all special moves of all fighters, and every pair of fighters.

Older notes: [M11](M11_NOTES.md), [M10](M10_NOTES.md), [M9](M9_NOTES.md), [M8](M8_NOTES.md), [M7](M7_NOTES.md),
[M6](M6_NOTES.md), [M5](M5_NOTES.md), [M4](M4_NOTES.md), [M3](M3_NOTES.md)
