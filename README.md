# CardBall

A Strat-O-Matic-style baseball simulation that runs locally in a tkinter window.
Follows the Strat-O-Matic Basic game dice: a white d6 picks the batter's (1-3) or pitcher's (4-6) card column, two red d6 pick the row (2-12), and a d20 resolves split results.

![python](https://img.shields.io/badge/python-3.9%2B-blue)

## Run it

```
python3 cardball.py
```

Needs Python 3 with tkinter. With no data file it plays real MLB teams and colors with fictional players.

## Real players (Retrosheet 1986)

1. Download the "Main CSV Download" from https://www.retrosheet.org/downloads/csvdownloads.html and unzip it.
2. `python3 build_season.py 1986 /path/to/unzipped_folder`
3. Keep the resulting `season_1986.json` next to `cardball.py`.

Cards are built from each player's season rates (small samples are regressed toward the league average).

## Controls

Next Batter, Finish Half-Inning, Auto-Play, Sim To End. Size -/+ buttons or Cmd/Ctrl +/- scale the whole window.

## Data credit

The information used here was obtained free of charge from and is copyrighted by Retrosheet.
Interested parties may contact Retrosheet at 20 Sunset Rd., Newark, DE 19711.
Team names and colors belong to their respective owners; this is a personal, non-commercial project.

## A Casey Stengel story

The best-known one is from 1919. Stengel was an outfielder who had just been traded from Brooklyn to Pittsburgh, and he came back to Ebbets Field as a visitor. The Brooklyn fans booed him loudly. As the story goes, he walked to the plate, doffed his cap in a courtly bow, and a sparrow flew out from under it. The crowd laughed, and the booing turned to cheering.

Historians argue about whether it really happened, but Stengel never discouraged it, and he later became famous as a manager for his joking double-talk, which people called "Stengelese."

It fits this project, because Stengel's Yankees won ten pennants in twelve years partly by platooning, using a lefty or righty hitter depending on who was pitching. The Advanced game's left/right cards come from the same idea, and it's one of the first things I'd add if you want to go beyond Basic.
