# M10 test build, 28 December 2026

A test build. Every check was made in the Ymir emulator. Nothing here is a promise about real hardware.

## New since M9

Everything here was measured in an emulator, not on a console.
- RESTART in the fight against Onslaught looks cleaner. On M9, a blue strip
  showed along the top edge of the black screen, and if you chose RESTART
  while he was still talking at the start, the empty stage stood there for
  almost two seconds first. Both are gone in our tests. The screen is black
  for about two thirds of a second in the fight and for about two seconds
  during his talk; then the fight begins again. We tried this with his first
  form only.
- In the ending with Jin, the brief broken pictures no longer showed in our
  test: we played it with three different teams. The same three on a test
  disc without this change showed them every time.
- The start is about four seconds shorter when the cartridge is fine: the
  loader no longer waits after its memory test. It still shows stripes for four
  seconds if the test finds a fault.
- When a second player joins and nobody moves the cursor, the VS screen no
  longer stays up almost a second longer than on M8, as it did on M9.

## How it was tested

In the Ymir emulator only, most of it once. M10 is M9 with a few small changes,
so some checks were made on test discs just before it.

On M10 itself:
- One full arcade game, from power-on through eight fights, the final boss, an
  ending and the credits to GAME OVER, without a crash. A program played it with
  controller presses only.
- The game's own demos for one hour (90 demos), without a crash or a freeze.
- The matchup that once crashed the game, in four games with different starts,
  each time with the routine behind that crash called 50 times. All four fights
  ended normally and the next ones started.
- About 18,000 button presses in fights, none lost. About a quarter of them ran
  on a test disc that differs from M10 in one data file.
- Torn pictures in fights: none on seven stages, one fight each.
- Speed in twelve fights: about the same as M9, 41.5 against 41.6 new pictures a
  second; single fights differ by up to 8 either way.
- Late sounds in the same fights: 11.3 % start more than 1/20 of a second late;
  M9 had 11.8 %.

On the test discs just before it:
- RESTART against Onslaught 9 times, and RESTART or REMATCH in ordinary fights
  15 times
- A second player joining during a fight 18 times, CHANGE STAGE 7 times
- The ending with Jin with three teams, and three more endings
- The menus, special moves, dashes and a practice replay

Not tested: a real Saturn, the other endings picture by picture, RESTART against
Onslaught's second form, and short taps while entering a name.

Some checks missed the limits we had set, and we accepted that. All are among the
known faults below:

- The white flash can stand for up to about 0.4 seconds after RESTART at the
  very start of a fight.
- One press can turn the helper roulette two places if the game stops for a
  moment just after it. M9 does the same.
- The music runs short once in the fight against Onslaught. It did on M9 too.
- After a whole arcade game, a demo can stand without its fighters for about
  five seconds.

The tool in [`maker/`](../maker/README.md) makes a disc with its own loader. That
disc was built from nothing once, started with three boot ROMs, and went through
one full arcade game to the credits. The other long tests above were not repeated
on it.

**If you built an M10 disc before 28 December 2026, 14:00 (US Eastern), please build it
again before you try it on a console.** The first loader could give up on a disc
drive that was only slow, or wait forever. We found this on a PC, not on a console.
The game itself is the same.

## Known faults

- THE GAME STOPS when you play Morrigan in EASY mode and press light punch
  and light kick together (A + X on the Saturn pad). The picture freezes;
  only switching the console off and on helps. Choose NORMAL mode for her.
- The game can probably also stop when the team hyper of Zangief, with
  Morrigan as his partner, hits. The computer can do this move too, also in
  the demo fights. We saw it on a test disc made after M10, which has the
  same wrong data; we have not seen it on M10 yet.
- In the second half of the fight against Onslaught, his giant body is
  missing: only his head and hands are drawn. The fight itself can be played
  to the end.
- There is no music on the character select screen and on the VS card. The
  select screen can be silent for half a minute, apart from your picks.
- When you pick a fighter or a helper, the arcade calls out the name. This
  disc almost always stays silent there: in the emulator, 2 of 24 calls
  played.
- The music of the win quote can start a little more than a second late,
  and may not play at all if you skip the quote quickly. The M5 disc does
  this too.
- When a player joins during the win quote, no music plays there.
  The M6 disc does this too.
- When a second player joins during a fight, the short challenger music
  doesn't play. Earlier discs do this too.
- In the fight against Onslaught, the music can jump back about four seconds
  once and play that piece again for about a second, while the game loads a
  fighter. On M9 the music ran short at the same place, for a little longer.
- In rare cases the music stops during a fight and only comes back with the
  next tune. We found this at four places in more than eight hours of recorded
  music from several discs; M5 and M6 did it too.
- In the demo fights after the title, about 3 in 10 sounds didn't play on
  the M5 disc, and there were silent stretches of up to about half a
  minute. We have not counted this again on this disc.
- Attract demos: fighters can be partly missing at the start of a demo, and
  a few yellow, brown or white squares can show for a moment.
- After a whole arcade game, the next demos can start without their
  fighters: the stage stands still with only their shadows and NOW LOADING,
  for up to about 5 seconds in our run. Then the demo runs normally. In the
  same test on M9, one fighter was missing for about 3 seconds, and the
  second demo stayed black for about 8 seconds instead.
- ARCADE MODE chosen after START in a demo: pink and grey blocks can show for
  about a second before the character select comes.
- START while a demo fight is loading: the menu can take up to about 40
  seconds to come. It is not a hang.
- The team super's split-face picture can show as a few coloured squares
  instead of the two faces, mostly early in a fight.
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
- If you choose RESTART while a fight is only just beginning, the white flash
  of the opening can stand for up to about 0.4 seconds, with PLEASE WAIT, and
  the black after it can last up to about 0.4 seconds. How long depends on the
  fight.
- We have not tried RESTART against Onslaught's second form.
- On the select screen and at CONTINUE, a short press can be missed when the
  game stands still for a moment while loading (rare). Hold the button a
  little longer or press again.
- The helper roulette can turn two places for one press when the game stops
  for a moment just after it. We forced this with stops of 3 to 8 screen
  refreshes; the M9 disc does the same.
- In the Ymir emulator, the old Japanese boot ROM 1.003 starts no disc we
  tried, not even an original game. M7 doesn't start there either. The boot
  ROMs 1.01a (US), 1.01 (Japan) and 1.00 (Japan) work. We have not tried a
  real console with boot ROM 1.003.

Older notes: [M9](M9_NOTES.md), [M8](M8_NOTES.md), [M7](M7_NOTES.md), [M6](M6_NOTES.md), [M5](M5_NOTES.md), [M4](M4_NOTES.md), [M3](M3_NOTES.md)
