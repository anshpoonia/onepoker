"""Inkling's word bank: things you can actually draw, in three difficulties.

Easy words are single, everyday objects. Medium words need a little scene or
an action. Hard words are ideas, places and compound things that take real
creativity to get across. Hosts can add their own words in the room settings.
"""

EASY = """
apple banana cat dog fish house tree sun moon star car bus boat ball book chair
table cup hat shoe sock key door window bed clock phone pizza cake egg bread
cheese carrot flower leaf cloud rain snowman bird duck frog snake spider bee
butterfly rabbit mouse horse cow pig sheep lion tiger elephant giraffe monkey
bear owl penguin whale shark crab octopus turtle snail ant worm kite balloon
candle lamp umbrella glasses pencil scissors spoon fork knife bottle box bag
ring crown sword guitar drum bell ladder rocket train plane bicycle truck
anchor heart smile eye nose ear hand foot tooth bone ghost robot dragon
mountain volcano island river bridge tent castle mango samosa kettle broom
bucket comb toothbrush mirror pillow shirt dress tie belt watch wallet
coin paint brush hammer nail saw axe magnet battery bulb fan sofa
""".split()

MEDIUM = """
waterfall rainbow lighthouse windmill skyscraper airport hospital library
campfire fireworks sandcastle treehouse igloo pyramid snowflake tornado
lightning earthquake sunrise sunset shadow reflection ponytail mustache beard
eyebrow fingerprint footprint skeleton zombie vampire mermaid unicorn wizard
pirate ninja astronaut firefighter doctor chef farmer clown magician
scarecrow mailbox parachute helicopter submarine skateboard rollercoaster
trampoline escalator elevator microscope telescope binoculars headphones
microphone camera keyboard laptop calculator thermometer stethoscope
compass hourglass treasure map passport suitcase backpack wheelchair
traffic-light zebra-crossing petrol-pump rickshaw tractor ambulance
jellyfish seahorse starfish dolphin peacock flamingo kangaroo camel
porcupine hedgehog chameleon dinosaur caterpillar cocoon beehive spiderweb
cactus mushroom coconut pineapple watermelon popcorn sandwich hamburger
noodles ice-cream lollipop cupcake pancake popsicle chai biryani jalebi
cricket badminton basketball football bowling archery boxing surfing
skiing fishing juggling yoga dancing sleeping sneezing yawning crying
laughing whistling knitting gardening cooking painting swimming climbing
""".split()

HARD = """
time-travel black-hole gravity electricity friendship jealousy nightmare
daydream homework deadline traffic-jam global-warming solar-system
evolution photosynthesis democracy inflation wi-fi password selfie
hashtag emoji meme podcast vacation wedding birthday-party graduation
job-interview first-date midlife-crisis haunted-house leaning-tower
great-wall taj-mahal eiffel-tower statue-of-liberty bermuda-triangle
northern-lights shooting-star eclipse tsunami avalanche quicksand
mirage oasis jungle-gym hot-air-balloon cable-car ferris-wheel
merry-go-round vending-machine washing-machine lawn-mower bunk-bed
alarm-clock power-cut monsoon holi diwali kite-festival rangoli
auto-rickshaw street-food road-trip bollywood cricket-match
gossip sarcasm awkward-silence brain-freeze butterflies-in-stomach
couch-potato bookworm night-owl early-bird elephant-in-the-room
piece-of-cake raining-cats-and-dogs cold-feet hot-potato
spill-the-beans break-the-ice once-in-a-blue-moon
recycling stage-fright sleepwalking hiccups insomnia procrastination
teamwork stock-market lottery-ticket treasure-hunt hide-and-seek
tug-of-war musical-chairs pillow-fight food-fight snowball-fight
group-photo video-call online-shopping self-checkout parallel-parking
speed-bump red-carpet standing-ovation pin-drop-silence trophy-cabinet
fortune-teller crystal-ball genie-lamp magic-carpet flying-saucer
alien-abduction space-station moon-landing message-in-a-bottle
desert-island shipwreck lighthouse-keeper sand-timer
""".split()


def display(word: str) -> str:
    """Bank entries use hyphens for spaces ("traffic-jam" -> "traffic jam")."""
    keep = {"wi-fi", "ice-cream"}
    return word if word in keep else word.replace("-", " ")


BANK = {
    "easy": sorted({display(w) for w in EASY}),
    "medium": sorted({display(w) for w in MEDIUM}),
    "hard": sorted({display(w) for w in HARD}),
}
