# M9 test build, 28 December 2026

A private test build. Every check was made in the Ymir emulator. Nothing here is a promise about real hardware.

## New since M8

Everything here was measured in an emulator, not on a console.
- In fights, the background no longer tears or jumps for a single picture.
  We counted this on seven stages: 701 times on a test disc with M8's
  fault, not once on this disc. The price: now and then a new picture comes
  one screen refresh (1/60 of a second) later, twice it was two, so that it
  is whole. In seven long fights that happened 115 times. The start of a
  fight in Dr. Wily's lab is a fault of its own (see the known faults).
- In Dr. Wily's lab, no more wrong pieces of background showed in our tests
  during a pause, after RESTART and after CHANGE STAGE.
- After CHANGE STAGE, the new stage comes up whole, with its fighters and
  bars. In all our test runs the screen stayed black, with NOW LOADING,
  until then.
- Very short taps (about 1/30 of a second) now arrive while the game reads
  from the disc. None of about 18,000 test presses in fights was lost;
  on M8 it was 3 of about 18,000, in the same tests. (Corrected: the tests
  covered fights only.)
- When a second player joins during a fight and moves the cursor, the select
  screen reacts much faster. It ran at about 40 % of its normal speed on M8
  and now runs at about 80 %.
- After a cursor move and the first pick there, the cursor for the second
  fighter answers after about a third of a second. On M8 it took more than a
  second.
- Changing your mind there costs far less waiting. In our tests with one
  change of mind for each fighter, the select screen was about 5 seconds
  shorter; with more changes, about 9 seconds.
- The big faces come about half a second to a second and a half sooner there
  than on M8.
- Are the fights faster? Not proven. In twelve test fights the difference to
  M8 (about 1 new picture a second) was within the usual scatter from fight
  to fight. Compared with M7, the same fights showed about 4 more new
  pictures a second on average.

## How it was tested

All in the Ymir emulator, most of it once. A full arcade run to the credits, the demos for an hour, ten cold starts,
practice replays, every special move, 12 joins of a second player, CHANGE STAGE 7 times, REMATCH and RESTART 12 times,
and twelve fights against M8 ran without a crash.

The fight that used to crash the game was played with four different starts, about 760,000 frames in all, without a
crash or a freeze. Three passed. In the fourth, the move that used to cause the crash never came up, so it counts as not
judged.

Some checks missed the limits we had set, and we accepted that:

- When nobody moves the cursor after a second player joins, one file is read twice, and the VS card stays up longer.
- After CHANGE TEAM, one of two runs was just over the limit.
- One ending shows the next scene's text on white for a fraction of a second. Our rule hadn't covered that.

Not compared: REMATCH and RESTART against M8, because the same stage never came up. They were checked against a fixed
limit instead. How long single pages of the credits stay black was not settled.

The known faults below describe what you may see. The disc has not run on a real Saturn.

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
  not checked this again on M9.
- In a super move, the background can stay black for a moment, usually under
  a tenth of a second, at times about a third. M7 does this too.
- A fighter who is hit flashes in violet for a moment. That is right: the
  arcade does it too. On the Saturn it can last a frame or so longer.
  (Corrected on 28 December: we first called it a wrong colour.)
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
- In the ending with Jin, two brief broken pictures can show. The M3 and M4
  discs do this too.
- In the staff credits, some pages may appear up to about half a second
  later than on M8.
- On the very last credits card, the CAPCOM logo can appear a few seconds
  after the rest of the picture. (Should be fixed; tell us if you see it.)
- Most fights still slow down now and then while the game loads. In our
  twelve test fights, every one had at least one stretch of two seconds or
  more at about 40 to 60 % of full speed, and shorter ones besides. The
  longest lasted almost 14 seconds. In all, it was a little over a tenth of
  the fight time. (Corrected: we first wrote 3 of 12 fights, by a much
  stricter measure.) How this looks on a real Saturn is one of the things
  this test is for.
- If you skip the winner's quote very early, SELECT YOUR HEROES! can be
  missing on the next screen for a moment. M6 does this too.
- A name under a fighter there can also be missing for a moment.
- When a second player joins during a fight, the select screen can still run
  a little slow, at about 80 % of its normal speed.
- On that screen, a small fighter figure can still be in pieces for a moment.
  In our tests this happened in 1 of 12 joins, for about a sixth of a second.
  On M8 it happened in 11 of 12, for up to about two thirds of a second at a
  time.
- While that screen comes up, only the fighters' names are there at first;
  the small figures follow with the big faces, up to about a second later.
  On M8 this could take a second and a half.
- If nobody moves the cursor after a second player joins, the VS card can
  stay up almost a second longer than on M8. The whole wait, counted from
  the join, was at most about half a second longer in our tests. The wait
  after CHANGE TEAM can also be about half a second longer.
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
- We have not tried RESTART in the fight against Onslaught. The screen may
  stay black a little longer there.
- In the Ymir emulator, the old Japanese boot ROM 1.003 starts no disc we
  tried, not even an original game. M7 doesn't start there either. The boot
  ROMs 1.01a (US), 1.01 (Japan) and 1.00 (Japan) work. We have not tried a
  real console with boot ROM 1.003.

Older notes: [M8](M8_NOTES.md), [M7](M7_NOTES.md), [M6](M6_NOTES.md), [M5](M5_NOTES.md), [M4](M4_NOTES.md), [M3](M3_NOTES.md)
