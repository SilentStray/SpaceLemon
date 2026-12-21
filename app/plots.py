"""What happens in stories: more things to do for one or two characters, and the ready-made stories by kind. story.py uses them."""

# what somebody does -> (tags for the picture, what the video model is told, how close it looks best). {a} is who, {h} her or his, {H} the same with a capital
ONE = {
    "Sings": ("singing, holding microphone, open mouth, closed eyes", "{a} sings into the microphone with feeling and sways gently.", "upper"),
    "Plays the guitar": ("playing instrument, acoustic guitar, holding instrument, light smile", "{a} plays the guitar, one hand strumming the strings, and nods along.", "thigh"),
    "Dances alone": ("dancing, arms up, smile, happy", "{a} dances cheerfully, {h} arms and hair swinging.", "full"),
    "Eats something": ("eating, holding food, happy", "{a} takes a bite, chews and smiles with delight.", "upper"),
    "Cooks": ("cooking, holding ladle, pot, steam, smile", "{a} stirs the pot. Steam rises, and {h} hair moves gently.", "upper"),
    "Reads a book": ("reading, open book, holding book, looking down", "{a} reads the book, turns a page and smiles a little.", "upper"),
    "Looks at a phone": ("holding phone, smartphone, looking down, light smile", "{a} looks at the phone, moves one thumb and raises {h} eyebrows.", "upper"),
    "Takes a photo": ("holding camera, taking picture, one eye closed", "{a} lifts the camera, presses the button and lowers it with a smile.", "upper"),
    "Checks a map": ("holding map, looking down, thinking", "{a} studies the map, follows a line with one finger and looks up.", "upper"),
    "Points ahead": ("pointing, outstretched arm, confident, open mouth", "{a} raises one arm and points ahead.", "thigh"),
    "Opens a door": ("opening door, hand on door, looking ahead, curious", "{a} pushes the door open slowly and looks inside. Light falls on {h} face.", "thigh"),
    "Peeks around a corner": ("peeking out, hiding, looking to the side, nervous", "{a} peeks out carefully, looks left and right and pulls {h} head back.", "upper"),
    "Holds a lantern": ("holding lantern, light particles, looking ahead, serious", "{a} raises the lantern. Its warm light flickers over {h} face.", "upper"),
    "Raises a sword": ("holding sword, fighting stance, determined, wind", "{a} raises the sword with both hands and holds it steady. {H} hair and clothes move in the wind.", "full"),
    "Casts a spell": ("casting spell, magic, magic circle, glowing, outstretched arm", "{a} stretches out one hand. Glowing light swirls around it and grows brighter.", "thigh"),
    "Jumps": ("jumping, midair, arms up, happy", "{a} jumps up, {h} hair and clothes floating, and comes down again.", "full"),
    "Crosses the arms": ("crossed arms, smirk, looking at viewer", "{a} crosses {h} arms, tilts {h} head and smirks.", "upper"),
    "Salutes": ("salute, light smile, standing", "{a} raises one hand to a salute and holds it.", "thigh"),
    "Sighs": ("sigh, closed eyes, tired", "{a} closes {h} eyes, breathes out slowly and lowers {h} shoulders.", "upper"),
    "Yawns": ("yawning, closed eyes, stretching, arms up", "{a} yawns, stretches both arms and blinks sleepily.", "upper"),
    "Is tearful with joy": ("happy tears, tears, smile, closed eyes", "{a} smiles while a tear runs down {h} cheek, and wipes it away.", "face"),
    "Is afraid": ("scared, wide-eyed, sweat, looking to the side", "{a} looks around with wide eyes and takes a trembling breath.", "face"),
    "Has an idea": ("index finger raised, open mouth, smile, wide-eyed", "{a} suddenly looks up, raises one finger and smiles.", "upper"),
    "Holds an umbrella": ("holding umbrella, rain, looking up", "{a} holds the umbrella and looks up at the falling rain.", "thigh"),
    "Holds flowers": ("holding bouquet, flower, blush, smile", "{a} lowers {h} face to the flowers, breathes in and smiles.", "upper"),
    "Opens a gift": ("holding gift, gift box, happy, open mouth", "{a} lifts the lid of the box, looks inside and beams.", "upper"),
    "Catches snowflakes": ("outstretched hand, snowflakes, snowing, looking up, smile", "{a} holds out one hand and watches the snowflakes land on it.", "upper"),
    "Holds a sparkler": ("holding sparkler, sparks, night, smile", "{a} moves the sparkler in small circles. Sparks light up {h} face.", "upper"),
    "Looks through a window": ("looking outside, window, hand on glass, from side", "{a} looks out through the window, one hand on the glass, and blinks slowly.", "upper"),
    "Works at a computer": ("typing, computer, keyboard, monitor, sitting, screen light", "{a} types quickly and leans towards the screen.", "upper"),
    "Kneels and looks closely": ("squatting, looking down, curious", "{a} leans down, looks closely at something on the ground and reaches out one hand.", "full"),
}
TWO = {
    "Whisper a secret": ("whispering, whispering in ear, hand to own mouth, surprised", "{a} whispers something into the ear of {b}, who opens both eyes wide.", "upper"),
    "Give a present": ("giving, holding gift, gift box, smile, looking at another", "{a} holds out a present, and {b} takes it with a surprised smile.", "thigh"),
    "Give flowers": ("giving, holding bouquet, blush, smile, looking at another", "{a} holds out the flowers. {b} takes them and smiles.", "thigh"),
    "Share an umbrella": ("shared umbrella, holding umbrella, rain, side by side, smile", "{a} and {b} stand close under one umbrella. Rain falls around them.", "thigh"),
    "Look at the stars": ("looking up, night sky, starry sky, side by side, smile", "{a} and {b} look up at the stars. A shooting star crosses the sky.", "thigh"),
    "Look into the distance": ("looking afar, side by side, wind, light smile", "{a} and {b} look into the distance. Their hair and clothes move in the wind.", "thigh"),
    "Cross swords": ("holding sword, sword fight, clashing, facing another, determined", "{a} and {b} press their swords against each other. Sparks fly.", "thigh"),
    "Ready to fight side by side": ("fighting stance, side by side, determined, looking ahead, wind", "{a} and {b} take up a fighting stance side by side. Their clothes move in the wind.", "thigh"),
    "Run together": ("running, side by side, open mouth, happy", "{a} and {b} run forward side by side, their hair flying.", "full"),
    "Laugh together": ("laughing, closed eyes, open mouth, happy, side by side", "{a} and {b} burst out laughing, their shoulders shaking.", "upper"),
    "Comfort": ("hand on another's shoulder, comforting, looking at another, gentle smile", "{a} puts one hand on the shoulder of {b}, who looks up and nods.", "thigh"),
    "Pinky promise": ("pinky swear, facing another, smile, looking at another", "{a} and {b} hook their little fingers together, shake them once and smile.", "upper"),
    "Look at a map together": ("holding map, looking down, side by side, pointing", "{a} points at a place on the map. {b} leans in and nods.", "thigh"),
    "Eat together": ("sitting, table, food, eating, smile, looking at another", "{a} and {b} sit at the table, eat and smile at each other.", "thigh"),
    "Sit by the fire": ("sitting, campfire, side by side, night, light smile", "{a} and {b} sit by the campfire. The light of the flames flickers over them.", "full"),
    "Sit back to back": ("sitting, back-to-back, light smile, closed eyes", "{a} and {b} sit back to back, breathe calmly and lean their heads together.", "full"),
    "Meet again": ("outstretched arms, facing another, happy, tears", "{a} and {b} step towards each other with open arms and smile.", "thigh"),
    "Are startled": ("surprised, wide-eyed, open mouth, looking to the side, side by side", "{a} and {b} jump with fright and look to the side with wide eyes.", "upper"),
    "Forehead to forehead": ("forehead-to-forehead, closed eyes, smile, facing another", "{a} and {b} lean their foreheads together, eyes closed, and breathe calmly.", "face"),
    "Cheers": ("toasting, holding cup, clinking, smile, looking at another", "{a} and {b} raise their cups, touch them together and laugh.", "thigh"),
    "Throw snowballs": ("snowball, snowball fight, throwing, snow, laughing", "{a} throws a snowball at {b}, and both laugh.", "full"),
}

KINDS = ("Everyday", "Romance", "Friendship", "Adventure", "Fantasy", "Science fiction", "Mystery", "Funny", "Seasons")
# kind, name, how many characters, what it is about, the place, the shots: (what happens, who: 0, 1 or 2 for both, seconds, camera, caption)
READY = (
    ("Everyday", "An unexpected meeting", 2, "Two people run into each other and go on together.", "", (
        ("Walks along", 0, 4, "right", "Just another ordinary day..."), ("Looks at the view", 1, 4, "in", "...or so it seemed."), ("Is surprised", 0, 3, "in", "Wait. Is that...?"), ("Turns around", 1, 4, "still", "{a}!"),
        ("Talk to each other", 2, 4, "in", "It has been so long."), ("High five", 2, 4, "out", "Just like old times."), ("Walking together", 2, 5, "left", "Some days turn out better than planned."))),
    ("Everyday", "A day in town", 1, "A stranger discovers a new place.", "", (
        ("Looks at the view", 0, 4, "in", "So this is the place."), ("Walks along", 0, 4, "right", ""), ("Looks around", 0, 4, "left", "It's bigger than I thought."), ("Is surprised", 0, 3, "in", "Oh! What's that?"),
        ("Drinks something", 0, 4, "in", ""), ("Laughs", 0, 3, "in", ""), ("Waves", 0, 5, "out", "I think I'll stay a while."))),
    ("Everyday", "Sunday morning", 1, "Nothing to do, and all day to do it.", "living room, indoors, bookshelf, potted plant, window, curtains, morning light", (
        ("Yawns", 0, 4, "in", "What time is it?"), ("Looks through a window", 0, 4, "in", ""), ("Cooks", 0, 4, "right", "Breakfast first."), ("Eats something", 0, 3, "in", "Perfect."), ("Reads a book", 0, 5, "left", "Only one more chapter..."), ("Sits and rests", 0, 5, "out", "...or five."))),
    ("Everyday", "The big concert", 1, "The first song in front of everybody.", "concert, stage, stage lights, spotlight, crowd silhouettes, night", (
        ("Is afraid", 0, 3, "in", "There are so many people."), ("Sighs", 0, 3, "in", "Breathe."), ("Walks along", 0, 4, "right", ""), ("Plays the guitar", 0, 5, "in", ""), ("Sings", 0, 5, "left", "This one is for you."), ("Is tearful with joy", 0, 4, "in", ""), ("Waves", 0, 4, "out", "Thank you!"))),

    ("Romance", "A first date", 2, "A little nervous, and then not at all.", "", (
        ("Looks around", 0, 4, "right", "Five minutes early. Or late?"), ("Waves", 1, 4, "still", "Over here!"), ("Is shy", 0, 3, "in", "Say something clever..."), ("Having a drink", 2, 5, "in", ""), ("Laughs", 1, 3, "in", "That was terrible."),
        ("Holding hands", 2, 4, "left", ""), ("Couple", 2, 5, "out", "So... again next week?"))),
    ("Romance", "Caught in the rain", 2, "One umbrella is enough for two.", "city, street, rain, wet ground, reflections, storefront, evening, warm window light", (
        ("Runs", 0, 3, "right", "Today of all days!"), ("Sighs", 0, 3, "in", "Soaked."), ("Holds an umbrella", 1, 4, "in", "Need a roof?"), ("Is shy", 0, 3, "in", ""), ("Share an umbrella", 2, 5, "in", "I'm going your way. I think."), ("Laugh together", 2, 4, "left", ""), ("Walking together", 2, 5, "out", "It can rain a little longer."))),
    ("Romance", "Dance with me", 2, "The last song of the evening.", "ballroom, chandelier, indoors, night, warm lighting, marble floor", (
        ("Looks around", 0, 4, "right", "The last song..."), ("Is shy", 1, 3, "in", "Now or never."), ("Give flowers", 2, 4, "in", "May I?"), ("Dancing", 2, 5, "right", ""), ("Forehead to forehead", 2, 5, "in", "You are not bad at this."), ("Couple", 2, 5, "out", "Neither are you."))),
    ("Romance", "Under the stars", 2, "What is hard to say by day.", "hill, grass, starry sky, night, milky way, shooting star, trees", (
        ("Look at the stars", 2, 5, "up", ""), ("Points ahead", 0, 3, "in", "There! Make a wish."), ("Smiles", 1, 3, "in", "I already have it."), ("Is surprised", 0, 3, "in", ""), ("Is shy", 0, 3, "in", "...oh."), ("Holding hands", 2, 4, "left", ""), ("Look at the stars", 2, 5, "out", "Me too."))),
    ("Romance", "Saying goodbye", 2, "One stays, one goes.", "", (
        ("Looks at the view", 0, 4, "in", "The road is long."), ("Is sad", 1, 3, "in", "Do you really have to go?"), ("Talk to each other", 2, 4, "in", "I will write to you."), ("Hug", 2, 4, "in", ""), ("Walks along", 0, 4, "out", ""),
        ("Reads a letter", 1, 4, "in", "\"Dear {b}...\""), ("Smiles", 1, 4, "in", "...see you in spring."))),
    ("Romance", "Home again", 2, "After a long time away.", "train station, platform, train, sunlight, steam, morning", (
        ("Looks at a phone", 1, 3, "in", "It should be here by now."), ("Looks around", 1, 4, "right", ""), ("Turns around", 0, 4, "in", "{b}?"), ("Is tearful with joy", 1, 3, "in", ""), ("Meet again", 2, 4, "in", ""), ("Hug", 2, 5, "in", "You are really here."), ("Walking together", 2, 5, "out", "Let's go home."))),

    ("Friendship", "Rivals", 2, "Neither of them gives in. Until they do.", "", (
        ("Is determined", 0, 4, "in", "Today it gets decided."), ("Is angry", 1, 3, "in", "You again."), ("Rivals", 2, 4, "still", ""), ("Argue", 2, 4, "in", "It was never my fault!"), ("Is surprised", 0, 3, "in", "...what did you just say?"),
        ("Laughs", 1, 4, "out", "Pfft..."), ("Shake hands", 2, 4, "out", "Same time tomorrow?"))),
    ("Friendship", "The promise", 2, "Whatever happens, they stand together.", "sunset, orange sky, hill, city in the distance, wind, grass", (
        ("Look into the distance", 2, 5, "in", "Do you think we can do it?"), ("Thinks", 1, 3, "in", "Alone? No."), ("Smiles", 0, 3, "in", "Good that we are two."), ("Pinky promise", 2, 4, "in", "Promise?"), ("Laugh together", 2, 4, "left", "Promise."), ("Back to back", 2, 5, "out", ""))),
    ("Friendship", "A friend in need", 2, "Sometimes it is enough that somebody is there.", "park, bench, autumn leaves, trees, soft light, evening", (
        ("Is sad", 0, 4, "in", "Nothing worked today."), ("Looks around", 1, 3, "right", "{a}?"), ("Comfort", 2, 4, "in", "Tell me everything."), ("Talk to each other", 2, 5, "left", ""), ("Eat together", 2, 4, "in", "First of all: cake."), ("Laugh together", 2, 4, "in", ""), ("Hug", 2, 5, "out", "Thank you."))),
    ("Friendship", "Road trip", 2, "No plan, but a full tank.", "desert road, open landscape, mountains, blue sky, sunlight", (
        ("Look at a map together", 2, 4, "in", "We should be here. Or here."), ("Points ahead", 0, 4, "right", "That way!"), ("Crosses the arms", 1, 3, "in", "You said that an hour ago."), ("Laugh together", 2, 4, "in", ""), ("Taking a selfie", 2, 4, "still", "For the record: we are lost."), ("Sit by the fire", 2, 5, "in", ""), ("Look at the stars", 2, 5, "up", "Best wrong turn ever."))),

    ("Adventure", "A brave start", 1, "Doubt first, then courage.", "", (
        ("Is sad", 0, 4, "in", "I can't do this."), ("Thinks", 0, 4, "in", "Or can I?"), ("Is determined", 0, 4, "in", "One step. Just one."), ("Runs", 0, 4, "right", ""), ("Looks at the view", 0, 5, "out", ""), ("Smiles", 0, 4, "in", "I did it."))),
    ("Adventure", "The treasure map", 2, "The map is old. The hunger for gold is new.", "jungle, ancient ruins, overgrown, light rays, vines, stone stairs", (
        ("Checks a map", 0, 4, "in", "Forty steps from the crooked tree..."), ("Look at a map together", 2, 4, "in", "You are holding it upside down."), ("Walking together", 2, 4, "right", ""), ("Kneels and looks closely", 1, 4, "in", "There is something here!"),
        ("Is surprised", 0, 3, "in", "That is not gold..."), ("Laughs", 1, 3, "in", "It is another map."), ("Run together", 2, 5, "left", "What are we waiting for?"))),
    ("Adventure", "Through the ruins", 1, "Something has been waiting here for a long time.", "ancient temple, dark, torches, stone pillars, dust, light rays, ruins", (
        ("Opens a door", 0, 4, "in", "Nobody has been here in centuries."), ("Holds a lantern", 0, 4, "right", ""), ("Looks around", 0, 4, "left", ""), ("Is afraid", 0, 3, "in", "What was that?"), ("Runs", 0, 4, "right", "Not good, not good!"), ("Laughs", 0, 4, "in", "...I'm going back tomorrow."))),
    ("Adventure", "Ship ahoy", 2, "The sea belongs to those who dare.", "ship deck, sailing ship, ocean, sails, blue sky, clouds, waves", (
        ("Looks at the view", 0, 4, "in", "Land! Or a very big whale."), ("Points ahead", 0, 3, "right", "Full speed ahead!"), ("Salutes", 1, 3, "in", "Aye, captain."), ("Look into the distance", 2, 5, "in", ""), ("Are startled", 2, 3, "in", "It is a whale."), ("Laugh together", 2, 4, "left", ""), ("Cheers", 2, 5, "out", "To the whale!"))),

    ("Fantasy", "The duel", 2, "Two blades, one crown, no words.", "castle courtyard, stone walls, banners, sunset, wind, orange sky", (
        ("Raises a sword", 0, 4, "in", "It did not have to come to this."), ("Is determined", 1, 3, "in", "Yes, it did."), ("Cross swords", 2, 4, "in", ""), ("Rivals", 2, 4, "right", ""), ("Is surprised", 1, 3, "in", "You let me win?"), ("Smiles", 0, 3, "in", "I let you live."), ("Shake hands", 2, 5, "out", "The crown can wait."))),
    ("Fantasy", "The first spell", 1, "It is in the book. How hard can it be?", "enchanted forest, glowing mushrooms, fireflies, giant trees, light rays, mist", (
        ("Reads a book", 0, 4, "in", "\"Say it clearly, and with feeling.\""), ("Thinks", 0, 3, "in", ""), ("Casts a spell", 0, 5, "in", ""), ("Is surprised", 0, 3, "in", "It works!"), ("Jumps", 0, 4, "up", "It works!!"), ("Kneels and looks closely", 0, 4, "in", "...why is everything blue?"), ("Laughs", 0, 4, "out", "Chapter two, then."))),
    ("Fantasy", "Before the storm", 2, "The last quiet evening.", "medieval camp, tents, night, campfire, mountains, stars", (
        ("Sit by the fire", 2, 5, "in", "Tomorrow, then."), ("Sighs", 1, 3, "in", "Are you afraid?"), ("Smiles", 0, 4, "in", "Of course. That is how I know I'm awake."), ("Comfort", 2, 4, "in", ""), ("Is determined", 1, 3, "in", ""), ("Ready to fight side by side", 2, 5, "in", "Side by side."))),
    ("Fantasy", "The dragon's gate", 1, "Every legend begins with a bad idea.", "castle, mountains, huge gate, clouds, fire glow, fantasy landscape", (
        ("Walks along", 0, 4, "right", "They all said: do not go."), ("Looks at the view", 0, 4, "up", "So I went."), ("Is afraid", 0, 3, "in", "It is breathing. The mountain is breathing."), ("Raises a sword", 0, 5, "in", ""), ("Casts a spell", 0, 5, "left", ""), ("Is surprised", 0, 3, "in", "You can talk?"), ("Drinks something", 0, 5, "out", "Dragons make excellent tea."))),

    ("Science fiction", "First contact", 1, "A signal from where nobody lives.", "spaceship interior, control panel, window, stars, planet, blue light", (
        ("Works at a computer", 0, 4, "in", "Day 412. Still nobody."), ("Yawns", 0, 3, "in", ""), ("Is surprised", 0, 3, "in", "A signal?"), ("Runs", 0, 4, "right", ""), ("Looks through a window", 0, 5, "in", ""), ("Waves", 0, 4, "in", "Hello..."), ("Is tearful with joy", 0, 4, "in", "...it waved back."))),
    ("Science fiction", "Lost between the stars", 2, "Two pilots, one working engine.", "space station, corridor, neon lights, window, stars, metal floor", (
        ("Sighs", 0, 3, "in", "How bad is it?"), ("Works at a computer", 1, 4, "in", "Do you want the truth?"), ("Argue", 2, 4, "in", "You said it only needed tape!"), ("Has an idea", 1, 3, "in", "Wait. The tape!"), ("Is afraid", 0, 3, "in", "Oh no."), ("Are startled", 2, 3, "in", ""), ("High five", 2, 4, "out", "Never doubt the tape."))),
    ("Science fiction", "Neon nights", 1, "In this city everybody runs from something.", "cyberpunk, neon lights, night, rain, city, skyscrapers, holograms", (
        ("Peeks around a corner", 0, 4, "in", "Two of them. Maybe three."), ("Looks at a phone", 0, 3, "in", "\"You have ten minutes.\""), ("Is determined", 0, 3, "in", "I need five."), ("Runs", 0, 4, "right", ""), ("Turns around", 0, 4, "in", ""), ("Crosses the arms", 0, 4, "in", "Too slow."), ("Looks at the view", 0, 5, "out", ""))),
    ("Science fiction", "A new world", 2, "The first steps on a planet without a name.", "alien planet, two moons, strange plants, glowing plants, purple sky", (
        ("Opens a door", 0, 4, "in", "The air is good. I hope."), ("Look into the distance", 2, 5, "right", ""), ("Kneels and looks closely", 1, 4, "in", "It is glowing. May I keep it?"), ("Laughs", 0, 3, "in", "It is keeping you."), ("Taking a selfie", 2, 4, "still", "Historic."), ("Walking together", 2, 5, "out", "So, what do we call it?"))),

    ("Mystery", "The locked room", 1, "There is only one key, and it is missing.", "old library, bookshelves, dim light, dust, desk lamp, night, indoors", (
        ("Looks around", 0, 4, "right", "Nobody came in. Nobody went out."), ("Kneels and looks closely", 0, 4, "in", ""), ("Thinks", 0, 4, "in", "Unless..."), ("Has an idea", 0, 3, "in", "Of course!"), ("Opens a door", 0, 5, "in", ""), ("Crosses the arms", 0, 4, "in", "Good evening. I was expecting you."))),
    ("Mystery", "A secret", 2, "One knows it. Now two do.", "misty street, night, street lamp, fog, old town, cobblestone", (
        ("Peeks around a corner", 0, 4, "in", "Were you followed?"), ("Looks around", 1, 3, "left", "I don't think so."), ("Whisper a secret", 2, 5, "in", ""), ("Is surprised", 1, 3, "in", "All this time?"), ("Pinky promise", 2, 4, "in", "Not a word."), ("Walks along", 1, 4, "out", "Who would believe me anyway?"))),
    ("Mystery", "The letter", 1, "It came sixty years too late.", "attic, wooden beams, old boxes, window, light rays, dust", (
        ("Kneels and looks closely", 0, 4, "in", "What is this doing here?"), ("Reads a letter", 0, 5, "in", "\"If you find this...\""), ("Is surprised", 0, 3, "in", ""), ("Looks through a window", 0, 4, "in", "\"...I waited at the bridge.\""), ("Is tearful with joy", 0, 4, "in", ""), ("Walks along", 0, 5, "out", "Then I'm going to the bridge."))),

    ("Funny", "The last slice", 2, "There is one left. There are two of them.", "kitchen, indoors, table, warm lighting, window", (
        ("Looks around", 0, 3, "right", "Nobody here..."), ("Is surprised", 1, 3, "in", "Put. It. Down."), ("Rivals", 2, 4, "in", ""), ("Argue", 2, 4, "in", "I was here first!"), ("Eats something", 0, 4, "in", ""), ("Is angry", 1, 3, "in", "..."), ("Laugh together", 2, 4, "out", "Fine. You are cooking next time."))),
    ("Funny", "Just one photo", 2, "How long can it take?", "", (
        ("Takes a photo", 0, 3, "in", "Smile!"), ("Winks", 1, 3, "in", ""), ("Sighs", 0, 3, "in", "Your eyes were closed. Again."), ("Taking a selfie", 2, 4, "still", "One more."), ("Yawns", 1, 3, "in", "Forty-one."), ("Argue", 2, 4, "in", "Then you take it!"), ("Laugh together", 2, 5, "out", "That one. That is the one."))),
    ("Funny", "Early bird", 1, "This time everything will be on time.", "bedroom, morning, sunlight, window, curtains, indoors", (
        ("Yawns", 0, 4, "in", "Plenty of time."), ("Drinks something", 0, 4, "in", "A calm start."), ("Looks at a phone", 0, 3, "in", ""), ("Is surprised", 0, 3, "in", "NINE?!"), ("Runs", 0, 4, "right", ""), ("Opens a door", 0, 4, "in", ""), ("Sighs", 0, 4, "in", "It's Sunday."))),

    ("Seasons", "First snow", 2, "Nobody is too old for a snowball.", "snow, snowing, village, houses, winter, trees, warm window light", (
        ("Catches snowflakes", 0, 4, "up", "It's snowing!"), ("Smiles", 1, 3, "in", "It is. You know what that means."), ("Is surprised", 0, 3, "in", "You wouldn't."), ("Throw snowballs", 2, 5, "right", ""), ("Laugh together", 2, 4, "in", ""), ("Having a drink", 2, 5, "in", "Truce?"), ("Hug", 2, 4, "out", "Truce."))),
    ("Seasons", "A gift for you", 2, "It is small, but it is the right one.", "living room, christmas tree, christmas lights, fireplace, indoors, night, warm lighting", (
        ("Is shy", 0, 3, "in", "It's nothing special..."), ("Give a present", 2, 4, "in", ""), ("Opens a gift", 1, 4, "in", ""), ("Is tearful with joy", 1, 4, "in", "You remembered."), ("Hug", 2, 5, "in", ""), ("Cheers", 2, 5, "out", "To us."))),
    ("Seasons", "Summer festival", 2, "Lanterns, music and a sky full of colours.", "summer festival, paper lanterns, night, food stalls, fireworks", (
        ("Walking together", 2, 4, "right", ""), ("Eats something", 1, 3, "in", "One of everything, please."), ("Holds a sparkler", 0, 4, "in", ""), ("Points ahead", 1, 3, "in", "It's starting!"), ("Look at the stars", 2, 5, "up", ""), ("Smiles", 0, 3, "in", "Beautiful."), ("Couple", 2, 5, "out", "Yes. It is."))),
    ("Seasons", "Beach day", 1, "The sun, the sea and no messages.", "beach, ocean, waves, sand, palm tree, blue sky, summer", (
        ("Runs", 0, 4, "right", "Finally!"), ("Jumps", 0, 4, "up", ""), ("Looks at the view", 0, 4, "in", ""), ("Looks at a phone", 0, 3, "in", "17 new messages."), ("Winks", 0, 3, "in", "No signal here. What a pity."), ("Sits and rests", 0, 5, "out", ""))),
    ("Seasons", "Night of the pumpkins", 2, "Something is rustling in the old house.", "halloween, jack-o'-lantern, night, full moon, old mansion, fog, bats", (
        ("Holds a lantern", 0, 4, "in", "It is only an old house."), ("Is afraid", 1, 3, "in", "Old houses don't knock."), ("Opens a door", 0, 4, "in", ""), ("Are startled", 2, 3, "in", ""), ("Run together", 2, 4, "right", ""), ("Laugh together", 2, 4, "in", "It was a cat."), ("Turns around", 1, 4, "in", "...since when do cats knock?"))),
)
