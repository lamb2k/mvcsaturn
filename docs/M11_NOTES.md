# M11 test build, 29 December 2026

A test build. Every check was made in the Ymir emulator. Nothing here is a promise about real hardware.

## New since M10

- The game no longer stops at two of Morrigan's moves: light punch and light
  kick together in EASY mode (A + X on the Saturn pad), and the team hyper
  that Zangief starts with Morrigan as his partner. The cause was four entries
  that were cut off in the middle in the small tables on the disc. All four
  are whole now. One of them only changes a speed of Shadow Lady, by too
  little to see.
- Onslaught is whole. In the second half of the fight against him, his giant
  body is there now. On M10 only his head and hands were drawn.
- The arcade's music plays on the character select screen, from the title
  screen and after CONTINUE. It starts a little more than a second after the
  screen opens and fades out when the first fighter is picked.
- The voice that calls out the name of the fighter or helper you pick is
  there. In our tests on discs just before this one, all 26 calls played. On
  M10 it was 2 of 24.
- When a second player joins during a fight, the new fight starts about one
  second sooner (eight test joins).
- In an arcade game, the next fight starts one to two seconds sooner. We
  measured six fights against a test disc made shortly after M10. Against
  Onslaught it is only about a fifth of a second.
- The fight against Onslaught no longer slows down as badly with some teams.
  On M10 the game could read the same program parts from the disc again and
  again. We played six test fights with Chun-Li and Venom on each disc: three
  became very slow on M10, none on M11. Some of the M11 fights were shorter,
  which helps a little.
- The black screen before an ending is about a third shorter. In five endings
  it lasted 2.4 to 3.4 seconds, against 3.8 to 5 seconds on a test disc made
  just before this one.
- In the fight against Onslaught, the music no longer ran short in three full
  test games. On M10 it jumped back about four seconds once.
- The helper roulette no longer turns two places for one press when the game
  stops for a moment just after it. Short presses on the character select
  screen and at CONTINUE no longer get lost when the game stops for up to
  about a quarter of a second. We forced such stops in the tests.
- Are the fights faster? Not proven. In 20 pairs of test fights, the game lost
  14.1 % of its speed on M11 and 15.9 % on M10.
  That difference is within the usual scatter from fight to fight.

## If you have an M10 disc

M11 is a new disc, not a patch: the program and some pictures have changed.

If you used the first M11 builder from 29 December, please download the new one
and build the disc again. The first one made an earlier version, in which long
fights against Onslaught could still become very slow.

## How it was tested

In the Ymir emulator only.

On our own M11 disc:
- One full arcade game, from power-on through eight fights, the final boss, an
  ending and the credits to GAME OVER, without a crash, and the six demos
  after it. A program played it with controller presses only.
- The game's own demos for one hour (93 demos), without a crash or a freeze.
- The matchup that once crashed the game, in three long games with different
  starts, each time with the routine behind that crash called 50 times. All
  three fights ended normally and the next ones started.
- Six fights against Onslaught with the same team, five endings, and twenty
  pairs of fights against M10 for the speed (see above), without a crash.
- Zangief's team hyper with Strider, with Venom and with Morrigan, and
  Morrigan's move in EASY mode: the game goes on.
- Practice mode: health and meter settings, a crouching and a blocking dummy,
  RECORD, PLAY once and in a loop, RESTART, and the ways back to the menus.

- The music and the called names on the character select screen, after the
  title and after CONTINUE, compared by a program with the arcade's own
  sounds: the right tune both times, and all six names.
- The CD music in test games, compared with the CD tracks: 15 of 15 pieces
  right.
- About 2,500 button presses in fights and 330 in the pause menu: none lost.
  In fights, about 7 % counted twice; on M10 it was 9 %.

On a disc made with the builder, with its own loader (the Fenrir download is
the same disc):
- One full build from nothing on Windows: exactly this disc.
- It starts with three boot ROMs, and in three starts from power-on it reached
  the end of the first fight. A damaged cartridge and a damaged file were both
  noticed at the start.
- One full arcade game through eight fights went to the credits, without a
  crash.

For the tests of moves, a test program kept health and super meter full.

Not tested: a real Saturn, the special moves of all fighters, and Zangief's
team hyper with every partner on this disc. On an earlier test disc, the 13
partners other than Morrigan passed.

## Known faults

- Big moves, above all team hypers, stutter the first time they are used in a
  fight, because the game loads their parts then. In the worst case, 48 of 66
  screen refreshes (a little under a second) brought no new picture. The
  longest single stop was about a quarter of a second.
- The music on the character select screen stops at the first pick. After that
  the screen is silent apart from the picks. It is also silent on the screen
  that shows your next opponent, and when a second player joins. The VS card
  has no music.
- The voice that calls out a name on the select screen can come up to about
  0.7 seconds after the pick. In our tests, 15 of 26 calls came within 0.2
  seconds.
- The music of the win quote can start a little more than a second late,
  and may not play at all if you skip the quote quickly. The M5 disc does
  this too.
- When a player joins during the win quote, no music plays there.
  The M6 disc does this too.
- When a second player joins during a fight, the short challenger music
  doesn't play. Earlier discs do this too.
- In rare cases the music stops during a fight and only comes back with the
  next tune. We found this at four places in more than eight hours of recorded
  music from several discs; M5 and M6 did it too.
- In the demo fights after the title, about 3 in 10 sounds didn't play on
  the M5 disc, and there were silent stretches of up to about half a
  minute. We have not counted this again on this disc.
- Attract demos: fighters can be partly missing at the start of a demo, and
  a few yellow, brown or white squares can show for a moment.
- After a whole arcade game, the next demos can start without their fighters:
  the stage stands still with only their shadows and NOW LOADING, for up to
  about 5 seconds on M10. Then the demo runs normally. In our six demos on M11
  it was up to about 3.6 seconds.
- ARCADE MODE chosen after START in a demo: pink and grey blocks can show for
  about a second before the character select comes.
- START while a demo fight is loading: the menu can take up to about 40
  seconds to come. It is not a hang.
- The team super's split-face picture can show as a few coloured squares
  instead of the two faces, mostly early in a fight. With some teams there is
  no room for one of the faces, so it is missing in the whole fight. We saw
  this with Venom and Hulk.
- In one of the game's own demos, the one on the city street, Zangief is
  missing for up to about 9 seconds in Venom's team attack. We haven't seen it
  in played fights. M10 does this too.
- The helper roulette can now and then stop one place off from the arcade.
- When a second player joins during a fight, the screen is black for about
  two thirds of a second after HERE COMES A NEW CHALLENGER, at times with
  only the words SELECT and YOUR HEROES, before the character select is
  there. Faces can show white for about a second.
- When a second player joins early in the win quote, the character select
  can come up to about a second later than on M6. In our other joins it
  came sooner than on M6.
- When a fight starts in Dr. Wily's lab, the middle of the background can
  be black for a moment (about a quarter of a second), and the lower part
  of the picture can jump a few times. The M3 disc does this too. We have
  not checked this again since M8.
- In a super move, the background can stay black for a moment, usually under
  a tenth of a second, at times about a third. M7 does this too.
- As the VS card ends, its colours can be wrong for an instant.
- Small pieces of background can be missing for a moment at the very
  start of a fight, or during supers on some stages.
- After MAIN MENU, EXIT TO MENU or START in a demo, the title takes 2 to 4
  seconds to come. The PARENTAL ADVISORY page can stay up for part of
  that time.
- On the character select screen after a fight, the big faces come
  later than the small ones, at times by a few seconds. If both players
  choose at once, they may not come at all.
- In the opening's demo fight, a few wrong blocks can show in the ice stage
  for a moment. The M4 disc does this too.
- In the staff credits, some pages may appear up to about half a second
  later than on M8.
- On the very last credits card, the CAPCOM logo can appear a few seconds
  after the rest of the picture. (Should be fixed; tell us if you see it.)
- Most fights still slow down now and then while the game loads. In our
  twelve test fights, all but one had at least one stretch of two seconds or
  more at about 40 to 60 % of full speed, and shorter ones besides. The
  longest lasted ten seconds. In all, it was a little over a tenth of the
  fight time. M9 is the same. How this looks on a real Saturn is one of the
  things this test is for.
- If you skip the winner's quote very early, SELECT YOUR HEROES! can be
  missing on the next screen for a moment. M6 does this too.
- A name under a fighter there can also be missing for a moment.
- When a second player joins during a fight, the select screen can still run
  a little slow, at about 80 % of its normal speed.
- On that screen, a small fighter figure can still be in pieces for a moment.
  On a test disc just before this one, this happened in 1 of 18 joins, for
  about an eighth of a second.
  On M8 it happened in 11 of 12, for up to about two thirds of a second at a
  time.
- While that screen comes up, only the fighters' names are there at first;
  the small figures follow with the big faces, up to about a second later.
  On M8 this could take a second and a half.
- On the VS screen, the background can break up for a single frame:
  on M7 its lower part went black for a moment, on others most of the
  picture turned into a small repeating pattern. We changed something there
  and haven't seen it since, but it was always rare.
- On M8, a few onlookers in the bath house could appear about a second late
  after a second player had joined. We didn't see it in our two test fights
  there on M9.
- When a second player joins during a fight, the character select can stand
  still for about a quarter of a second while it comes up, at times with the
  small faces not quite in place yet. The game is loading then.
- In practice, for a single frame before the screen goes black after RECORD
  or PLAY, a piece of the background can be wrong.
- If you pause at the very moment the screen flashes white, the sky behind
  the fighters can be black until you go on.
- After RESTART the screen can stay black for up to about 0.8 seconds with
  some teams, because the game reads the fighters' first poses again. If you
  choose RESTART while a fight is only just beginning, the white flash of the
  opening can stand for up to about 0.4 seconds before that, with PLEASE WAIT.
  A cure is planned for a later build.
- RESTART and CONTINUE against Onslaught's second form were tried once each,
  on a test disc just before this one. Nothing was wrong there.
- On the select screen and at CONTINUE, a short press may still be missed when
  the game stands still for longer than a quarter of a second while loading
  (rare). Hold the button a little longer or press again.
- In the Ymir emulator, the old Japanese boot ROM 1.003 starts no disc we
  tried, not even an original game. M7 doesn't start there either. The boot
  ROMs 1.01a (US), 1.01 (Japan) and 1.00 (Japan) work. We have not tried a
  real console with boot ROM 1.003.

Older notes: [M10](M10_NOTES.md), [M9](M9_NOTES.md), [M8](M8_NOTES.md), [M7](M7_NOTES.md), [M6](M6_NOTES.md), [M5](M5_NOTES.md), [M4](M4_NOTES.md), [M3](M3_NOTES.md)
