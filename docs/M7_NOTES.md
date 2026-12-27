# M7 test build, 27 December 2026

A private test build. Every check was made in the Ymir emulator. Nothing here is a promise about real hardware.

## New since M6

- After busy moments, the picture goes back to its full rate sooner. How
  much you notice depends on the fight: in our emulator tests, short
  recordings of one fight gained about 1 new picture a second, and a set of
  long fights with many teams gained about 8 on average. On average the game
  ran no slower for it. We don't know yet how this looks on a real Saturn;
  please tell us.
- After RESTART or REMATCH, the fighters of the fight before no longer
  flash up in the new one.
- After CHANGE STAGE, REMATCH and RESTART stay on the stage you chose.
- In PRACTICE, CHARACTER SELECT now opens the select screen also while a
  replay loop is playing.
- When a second player joins during a fight, the broken picture after HERE
  COMES A NEW CHALLENGER didn't show in any of our test runs, and the
  character select is there about a second sooner. In rare cases the card
  might still flash up for a moment.
- The last picture of a fight or win quote now goes to black before the
  character select instead of breaking up, in all our test runs.

## How it was tested

All in the Ymir emulator. A full arcade run to the credits, the demos for an hour, ten cold starts, practice replays,
second players joining, and long fights with many teams ran without a crash.

The fight that used to crash the game was played with three different starts. Two passed. The third ran for three hours
without a crash or a freeze, but never reached the spot in question, so it counts as not judged.

Some checks missed the limits we had set, and we accepted that: skipping the win quote very early, joining during the
win quote, and the first pictures after RESTART and REMATCH. The known faults below describe what you may see.

## Known faults

- There is no music on the character select screen and on the VS card. The
  select screen can be silent for half a minute, apart from your picks.
- The music of the win quote can start a little more than a second late,
  and may not play at all if you skip the quote quickly. The M5 disc does
  this too.
- When a player joins during the win quote, no music plays there.
  The M6 disc does this too.
- When a second player joins during a fight, the short challenger music
  doesn't play. Earlier discs do this too.
- In the demo fights after the title, about 3 in 10 sounds didn't play on
  the M5 disc, and there were silent stretches of up to about half a
  minute. We have not counted this again on this disc.
- Attract demos: fighters can be partly missing at the start of a demo, and
  a few yellow, brown or white squares can show for a moment.
- ARCADE MODE chosen after START in a demo: pink and grey blocks can show for
  about a second before the character select comes.
- START while a demo fight is loading: the menu can take up to about 40
  seconds to come. It is not a hang.
- The team super's split-face picture can show as a few coloured squares
  instead of the two faces, mostly early in a fight.
- The helper roulette can now and then stop one place off from the arcade.
- When a second player joins during a fight, the screen is black for about a
  second and a half after HERE COMES A NEW CHALLENGER, at times with only
  the words SELECT and YOUR HEROES, before the character select is there.
  Faces can show white for about a second.
- When a second player joins early in the win quote, the character select
  can come up to about a second later than on M6. In our other joins it
  came sooner than on M6.
- After RESTART or REMATCH, a part of the background can now and then sit
  too low or look torn for an instant, just before the new fight appears.
  We have seen this on the mountain stage and on the stage with the big
  stairs.
- When a fight starts in Dr. Wily's lab, the middle of the background can
  be black for a moment (about a quarter of a second), and the lower part
  of the picture can jump a few times. The M3 disc does this too.
- As the VS card ends, its colours can be wrong for an instant.
- Small pieces of background can be missing for a moment at the very
  start of a fight, or during supers on some stages.
- After MAIN MENU, EXIT TO MENU or START in a demo, the title takes 2 to 4
  seconds to come. The PARENTAL ADVISORY page can stay up for part of
  that time.
- On the character select screen after a fight, the big faces come
  later than the small ones, at times by a few seconds. If both players
  choose at once, they may not come at all.
- If you press a button on the very first pages after power-on (version and
  warning), the Spider-Man picture in the first opening can turn into wrong
  blocks for up to about two seconds. If you press nothing there, it stays
  right.
- In the opening's demo fight, a few wrong blocks can show in the ice stage
  for a moment. The M4 disc does this too.
- In at least one ending, single pictures can show a piece of the
  background broken for a moment. The M3 and M4 discs do this too.
- On the very last credits card, the CAPCOM logo can appear a few seconds
  after the rest of the picture. (Should be fixed; tell us if you see it.)
- Some fights slow down or pause briefly while the game loads; how often
  is one of the things this test is for.
- When a second player joins during a fight, the big faces can come up to
  about half a second later than on M6; the character select itself is
  there sooner than before.
- If you skip the winner's quote very early, SELECT YOUR HEROES! can be
  missing on the next screen for a moment. M6 does this too.
- A name under a fighter there can also be missing for a moment.
- If you press START at the very moment the screen flashes white, the pause
  screen can stay plain white, and you can't see the menu. The game has not
  crashed: press B to go on.
- When a second player joins during a fight and moves the cursor on the
  select screen, the game gets very slow for several seconds and can miss
  button presses. Hold the button a little longer or press again.
- On the select screen, a small fighter figure can be in pieces for a bit
  more than half a second when the cursor lands on it. After CHANGE TEAM, or
  when a second player joins, one could also be missing for a moment.
- On the VS screen, the background can break up for a single frame: on this
  disc its lower part went black for a moment, on others most of the picture
  turned into a small repeating pattern.
- After a second player has joined, a few onlookers in the bath house can
  appear about a second late.

Older notes: [M6](M6_NOTES.md), [M5](M5_NOTES.md), [M4](M4_NOTES.md), [M3](M3_NOTES.md)
