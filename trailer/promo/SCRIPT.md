# Out on Parole: "Cash Calloway Makes a Trailer"

A promo for Out on Parole, told by its main character. Cash Calloway walks
into his farmhouse on a rainy night, sits at the laptop and opens his ArtCraft
apps. In FilmCraft he opens the project of this very promo and scrubs back to
the day he arrived. There, he sits at the same laptop and types his story in
WordCraft. Back in the present he hits Export, and the screen goes full into
the over-the-top trailer he made, which ends with credits.

Everything is made without generative AI except the voice, which is Kokoro
(offline text to speech). The world, the character, the house, the apps on the
laptop and every screen recording are real and scripted. The score is
synthesised in numpy, and the sound effects come from the game or are
synthesised.

## The character

**Cash Calloway.** He did eight years, was paroled to his late uncle's farm and
was given one rule. He narrates the whole film in a dry, low voice, then puts
on a movie-trailer voice for his trailer. The name is set in one place,
`promo.json`, which the voice lines, WordCraft text and credits are built from.

## Structure (about 4 min 30 s)

| Part | Where | Picture | Time |
|---|---|---|---|
| 1. Tonight | farm, night, rain | walks up the path, in, sits, opens PhotoCraft, EffectCraft, FilmCraft; drags the playhead back | 0:00 to 1:15 |
| 2. Day one | farm, sunny morning | walks from the road to the house, sits, opens WordCraft, types his story, saves | 1:15 to 2:10 |
| 3. Render | night again | FilmCraft: playhead to the end, Export, push into the screen | 2:10 to 2:25 |
| 4. The trailer | fullscreen | country, combine, riding, tornado, cities, sky, rain, chase, views; title cards | 2:25 to 4:10 |
| 5. Credits | | rolling credits, then a closing sting at the desk | 4:10 to 4:35 |

The FilmCraft project he opens is real: it holds the Day one footage, the
Tonight footage (an earlier take) and the trailer. When he scrubs back, the
Program monitor shows him arriving, and the film pushes into that frame.

## Voice lines

Lines are in `promo.json` (`lines`), one id each. Wording is checked against
the README so the trailer claims only what the game does.

### 1. Tonight

- **n01** They let me out on a Tuesday.
- **n02** Gave me a bus ticket, my uncle's farm... and one rule.
- **n03** Stay out of trouble.
- **n04** So I stayed in. My uncle left me a laptop. It runs real programs. Don't ask me how.
- **n05** A man needs a hobby.
- **n06** Or three.
- **n07** Every man's got a story. Mine's got a timeline.
- **n08** Let me take you back.

### 2. Day one

- **n09** Day one. Six hours a free man. Corn on every side, and a cow staring at me like it knew.
- **n10** First thing I did was write it all down.
- **w01 to w07** He reads what he types (the WordCraft text below).

### 3. Render

- **n11** That was day one. Tonight, I finish the job.
- **n12** Every great story deserves a trailer. Over the top. No budget. No permission.
- **n13** Roll it.

### 4. The trailer (his trailer voice)

- **t01** In a world... where one man... got out on parole...
- **t02** ...he was given one simple rule.
- **t03** Stay. Out. Of. Trouble.
- **t04** He lasted forty minutes.
- **t05** That is not his combine.
- **t06** Nobody tells you that you can ride a cow.
- **t07** Then the sky got involved.
- **t08** So he left the farm, for the city. Any city on Earth. Real streets, straight from OpenStreetMap.
- **t09** Real street names. Real traffic lights. He stopped at almost all of them.
- **t10** Under a real sky. The sun, the moon and the stars, right where they would be tonight.
- **t11** Rain on the streets. Less grip on the road.
- **t12** And the cops? The cops had opinions.
- **t13** When the world got too real, he changed how he saw it. Pixel. ASCII. Cyber.
- **t14** One man. One farm. Every city on Earth.
- **t15** Out on Parole.

### 5. Closing sting

- **s01** Render's done. Now... about that combine.

## What he types in WordCraft

Title (Heading 1): **The Story of Cash Calloway**

> My name is Cash Calloway.
> I did eight years for a crime I mostly committed.
> The parole board gave me my uncle's farm and one rule: stay out of trouble.
> Out here it is quiet. Corn. Cows. A combine nobody is watching.
> And past the corn? Any city on Earth.
> I am going to be good.
> Mostly.

Saved as `The Story of Cash Calloway.docx`.

## Sound

- Voice: Kokoro-82M, one male voice for all of Cash's lines, levelled. The
  trailer lines get a deeper, wider treatment.
- Tonight and Day one: the game's own recorded sound (rain, footsteps, wind),
  plus key clicks and mouse clicks synthesised from the session event logs, so
  each key sound lands on a typed character.
- Trailer: a numpy score with low brass "braams" on the title cards, drums,
  risers and a final hit, cut to the trailer's beat times.
