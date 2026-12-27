"""What the reader must and must not get out of a message. Rows are real ways people write."""

import json
import re
import time
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from twiggy.domain.consent import answer
from twiggy.domain.reading import read
from twiggy.domain.words import CUISINES, DISH_NAMES, MENU_WORDS, plain

DATA = Path(__file__).parents[2] / "data"
RESTAURANTS = json.loads((DATA / "restaurants.json").read_text(encoding="utf-8"))
DISHES = json.loads((DATA / "dishes.json").read_text(encoding="utf-8"))
BENGALURU = [r["name"] for r in RESTAURANTS if r["city"] == "Bengaluru"]

YES = """
yes | yes please | yep | yeah sure | go ahead | place it | order it | do it | proceed | haan ji | ji haan | hn
haan bhai kar do | krdo | order kar dijiye | theek hai | thik h | mangwa do | haan jaldi bhej do | kar do na
chalega | pakka | हाँ | ठीक है कर दो | 👍 | no changes, place it | nothing else, confirm
aur kuch nahi, order kar do | Yes! | YES | yesss | haaaan | ok | okay | sure | confirm | yes, place the order
ok place it | haan | order kar do | yes yes | confirm it please | sure, go ahead | bhej do | yes looks good
perfect, place it | ok great, go ahead | हां जी | कर दो | go ahead then | ok then | haan ab theek hai
ok ye hi bhej do | ok go ahead with that | ya | y | done | bilkul | chalo kar do | go for it | yes thats fine
sounds good | let's do it | sure why not | yes thank you | place it, thanks | order now | I'll take it
bas itna hi, kar do | haan yahi bhej do | go | ji | bhej do na | ho jaane do | जी | ओके | भेजो | बिल्कुल
yes I am sure | book kar do | haan yeh sahi hai
"""

NOT_YES = """
yes but make it two | haan do kar do | ok and add a vada | yes if it comes in 30 minutes
yes if there are no nuts | yes, schedule it for 8pm | haan kal subah bhejna | yes, to my office | haan ruko
yes wait | I'll confirm later | abhi mat karo | cancel kar do | rehne do | jaane do | order mat karo | yeah no
did you place the order? | order ho gaya | order kar diya kya | yes? | yes I'm vegetarian | my wife said yes
confirm the total first | yes same as yesterday | don't order | do not place it | no | nahi | wait | hold on
not now | later | yes 2 | ok ok 2 | haan lekin paneer hata do | yes without onion | is it ok? | ok?
what is the total | yes to the first one | kya order kar du | place it tomorrow | yes and cancel the other one
sure is spicy | order | please | thanks | thank you | ok thanks | hmm | nice | looks good | k | good | accha
the order | place an order for idli | yes from another restaurant | haan paneer wala | order karna hai | do
yes not | no yes | haan nahi | yes no | ok no | y n | bas karo | bas karo yaar | ab bas karo | बस करो | ha ha ha
हा हा हा | I am fine | I am done | ok I get it | it works | 👍👎 | 👎 | chalo | chalo bye | accha ji | thanks ji
ok bas | that's it | haan rehne do | band karo yeh sab | not that | ok not this one | bhook nahi hai
I'm not hungry | not sure | no then | haan but how much time | mujhe nahi mangwana
theek hai kuch nahi | yes and | nhi rehne dijiye | done with this | haan mat bhejo
yes I was just asking | sure thanks, later | it's ok
"""


def rows(table: str) -> list[str]:
    return [cell.strip() for line in table.strip().splitlines() for cell in line.split(" | ")]


@pytest.mark.parametrize("text", rows(YES))
def test_a_yes_is_a_yes(text: str) -> None:
    assert answer(text) == "yes"


@pytest.mark.parametrize("text", rows(NOT_YES))
def test_anything_more_than_a_yes_is_not_a_yes(text: str) -> None:
    assert answer(text) != "yes"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("no", "no"),
        ("nahi", "no"),
        ("no thanks", "no"),
        ("cancel kar do", "no"),
        ("rehne do", "no"),
        ("order mat karo", "no"),
        ("yeah no", "no"),
        ("bas karo yaar", "no"),
        ("band karo yeh sab", "no"),
        ("mujhe nahi mangwana", "no"),
        ("👎", "no"),
        ("wait", "hold"),
        ("haan ruko", "hold"),
        ("one minute", "hold"),
        ("abhi mat karo", "hold"),
        ("I'll confirm later", "hold"),
        ("hmm", "weak"),
        ("nice", "weak"),
        ("ok thanks", "weak"),
        ("ha ha ha", "weak"),
        ("ha ha ha ha", "weak"),
        ("hahaha", "weak"),
        ("wait a second", "hold"),
        ("on second thought no", "no"),
        ("it's ok", "weak"),
        ("howdu", "weak"),
        ("make it two", None),
        ("a vada", None),
        ("", None),
    ],
)
def test_the_other_answers(text: str, expected: str | None) -> None:
    assert answer(text) == expected


VEG, NONVEG = {"diet": "veg"}, {"nonveg_wanted": True}


@pytest.mark.parametrize(
    ("text", "facts"),
    [
        # The contest's own sentences.
        (
            "order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian",
            {
                "max_total": 300,
                "max_eta": 30,
                "min_spice": 3,
                "diet": "veg",
                "avoid": {"peanut"},
                "diet_is_their_own": True,
            },
        ),
        ("get me a light jain lunch", {"diet": "jain"}),
        ("I want prawn curry", {"dish_words": ("prawn", "curry")}),
        ("something nice", {"is_vague": True}),
        (
            "order 10 paneer biryanis for the office",
            {"quantity": 10, "quantity_is": "count", "dish_words": ("paneer", "biryani")},
        ),
        ("order from Spice House 7, whatever they recommend", {"restaurant_asked": "spice house 7"}),
        (
            "a vegetarian dinner without dairy under 350",
            {"max_total": 350, "diet": "veg", "avoid": {"dairy"}},
        ),
        ("chicken biryani for two", {"quantity": 2, "quantity_is": "count", "dish_words": ("chicken", "biryani")}),
        ("jain food, gluten free", {"diet": "jain", "avoid": {"gluten"}}),
        ("chinese food, I am allergic to soy", {"cuisine": "Chinese", "avoid": {"soy"}}),
        ("make it two", {"quantity": 2, "quantity_is": "set"}),
        ("egg fried rice please", {"dish_words": ("egg", "fried", "rice")}),
        ("a dessert under 150", {"max_total": 150, "cuisine": "Desserts"}),
        # The brief's own sentence.
        (
            "order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian",
            {
                "max_total": 300,
                "max_eta": 30,
                "min_spice": 3,
                "diet": "veg",
                "avoid": {"peanut"},
                "diet_is_their_own": True,
            },
        ),
        # Money, in every spelling.
        ("dosa under Rs. 1,500", {"max_total": 1500, "dish_words": ("dosa",)}),
        ("dosa under 300rs", {"max_total": 300, "dish_words": ("dosa",)}),
        ("dosa for 200 rupees", {"max_total": 200, "dish_words": ("dosa",)}),
        ("₹300 ke andar dosa", {"max_total": 300, "dish_words": ("dosa",), "hinglish": True}),
        ("do sau rupaye tak kuch veg", {"max_total": 200, "diet": "veg", "hinglish": True}),
        ("dedh sau mein dosa", {"max_total": 150, "dish_words": ("dosa",), "hinglish": True}),
        ("sadhe teen sau ke andar biryani", {"max_total": 350, "dish_words": ("biryani",), "hinglish": True}),
        ("dhai sau ka dosa", {"max_total": 250, "dish_words": ("dosa",), "hinglish": True}),
        ("dosa between 200 and 300", {"max_total": 300, "dish_words": ("dosa",)}),
        ("food for the team, budget 5k", {"max_total": 5000}),
        ("2 dosas under 150 each", {"max_each": 150, "quantity": 2, "quantity_is": "count", "dish_words": ("dosa",)}),
        ("dosa under ₹200 per plate", {"max_each": 200, "dish_words": ("dosa",)}),
        ("less than four hundred rupees, paneer", {"max_total": 400, "dish_words": ("paneer",)}),
        # Time.
        ("dosa within half an hour", {"max_eta": 30, "dish_words": ("dosa",)}),
        ("dosa in 45 mins", {"max_eta": 45, "dish_words": ("dosa",)}),
        ("aadhe ghante mein dosa", {"max_eta": 30, "dish_words": ("dosa",), "hinglish": True}),
        ("dosa in an hour", {"max_eta": 60, "dish_words": ("dosa",)}),
        ("dosa in 1.5 hours", {"max_eta": 90, "dish_words": ("dosa",)}),
        ("bis minute mein idli", {"max_eta": 20, "dish_words": ("idli",), "hinglish": True}),
        ("send a dosa at 8pm", {"cannot_pass_on": ("time",), "dish_words": ("dosa",)}),
        ("dosa kal subah ke liye", {"cannot_pass_on": ("time",), "dish_words": ("dosa",), "hinglish": True}),
        # Allergies and what is not one.
        ("I'm not allergic to peanuts, get me a dosa", {"dish_words": ("dosa",)}),
        ("koi allergy nahi hai, dosa bhejo", {"dish_words": ("dosa",), "hinglish": True}),
        ("dosa with extra peanuts", {"dish_words": ("dosa", "peanut")}),
        ("moongfali se allergy hai", {"avoid": {"peanut"}, "hinglish": True}),
        ("mujhe doodh se allergy hai, kuch do", {"avoid": {"dairy"}, "hinglish": True}),
        ("no nuts please", {"avoid": {"peanut", "tree_nut"}}),
        ("allergic to nuts and milk", {"avoid": {"peanut", "tree_nut", "dairy"}}),
        (
            "allergic to nuts, milk, and eggs; want biryani",
            {"avoid": {"peanut", "tree_nut", "dairy", "egg"}, "dish_words": ("biryani",)},
        ),
        ("I have a shellfish allergy", {"avoid": {"shellfish"}}),
        ("allergic to sesame", {"avoid_other": {"sesame"}}),
        ("lactose intolerant, want curry", {"avoid": {"dairy"}, "dish_words": ("curry",)}),
        ("I can't have gluten", {"avoid": {"gluten"}}),
        ("without egg", {"avoid": {"egg"}}),
        ("eggless please", {"avoid": {"egg"}}),
        ("coconut curry", {"dish_words": ("curry",), "unknown": ("coconut",)}),
        ("no fish, allergic to fish", {"avoid_other": {"fish"}}),
        ("allergic to paprika", {"avoid_other": {"paprika"}}),
        ("allergic to ok", {"unnamed_allergy": True}),
        ("allergic to chicken biryani", {"unnamed_allergy": True, "dish_words": ("chicken", "biryani")}),
        ("allergic to nothing", {}),
        ("no problem with nuts, get me a dosa", {"dish_words": ("dosa",)}),
        ("milk doesn't suit me", {"avoid": {"dairy"}}),
        ("मुझे मूंगफली से एलर्जी है", {"avoid": {"peanut"}, "hinglish": True}),
        # Diet is about the eater. "Veg" beside a dish is only that dish.
        ("veg biryani", {"dish_words": ("veg", "biryani")}),
        ("I'm veg, get me biryani", {"diet": "veg", "dish_words": ("biryani",), "diet_is_their_own": True}),
        ("pure veg food", VEG),
        ("only veg", VEG),
        ("main shakahari hoon", {"diet": "veg", "is_introduction": True, "hinglish": True, "diet_is_their_own": True}),
        ("vegan curry", {"diet": "veg", "avoid": {"dairy", "egg"}, "dish_words": ("curry",)}),
        ("I'm eggetarian, something spicy", {"diet": "eggetarian", "min_spice": 3, "diet_is_their_own": True}),
        ("no onion no garlic", {"diet": "jain", "is_introduction": True}),
        ("bina pyaaz lehsun ka khana", {"diet": "jain", "hinglish": True}),
        ("non veg please", NONVEG),
        ("non-veg biryani", {"nonveg_wanted": True, "dish_words": ("biryani",)}),
        ("not vegetarian, want chicken", {"dish_words": ("chicken",)}),
        ("no paneer today, something else", {"without": {"paneer"}}),
        ("anything but biryani", {"without": {"biryani"}}),
        ("not the dosa, the vada", {"without": {"dosa"}, "dish_words": ("vada",)}),
        ("no south indian please, chinese", {"without_cuisines": {"South Indian"}, "cuisine": "Chinese"}),
        ("why not paneer", {"dish_words": ("paneer",)}),
        ("i eat egg but no meat", {"diet": "eggetarian", "is_introduction": True, "diet_is_their_own": True}),
        ("we are jains", {"diet": "jain", "is_introduction": True, "diet_is_their_own": True}),
        ("pyaz lahsun nahi", {"diet": "jain", "is_introduction": True, "hinglish": True}),
        ("I am vegetarian, get me lunch", VEG | {"diet_is_their_own": True}),
        ("i dont mind non veg", NONVEG),
        # Spice.
        ("not too spicy dosa", {"max_spice": 2, "dish_words": ("dosa",)}),
        ("mild curry", {"max_spice": 1, "dish_words": ("curry",)}),
        ("very spicy chicken", {"min_spice": 4, "dish_words": ("chicken",)}),
        ("a little spicy", {"min_spice": 1, "max_spice": 2}),
        ("kuch teekha khana hai", {"min_spice": 3, "hinglish": True}),
        ("something less spicy", {"max_spice": 2}),
        ("कुछ तीखा खिलाओ", {"min_spice": 3, "hinglish": True}),
        # Numbers that are not amounts.
        ("order kar do", {"is_vague": True, "hinglish": True}),
        ("do dosa", {"quantity": 2, "quantity_is": "count", "dish_words": ("dosa",)}),
        ("teen plate idli", {"quantity": 3, "quantity_is": "count", "dish_words": ("idli",), "hinglish": True}),
        ("add a vada", {"quantity": 1, "quantity_is": "add", "dish_words": ("vada",)}),
        ("ek vada aur", {"quantity": 1, "quantity_is": "add", "dish_words": ("vada",), "hinglish": True}),
        (
            "jeera rice bhi daal do",
            {"quantity": 1, "quantity_is": "add", "dish_words": ("jeera", "rice"), "hinglish": True},
        ),
        ("two more", {"quantity": 2, "quantity_is": "add"}),
        ("another one", {"quantity": 1, "quantity_is": "add"}),
        ("double it", {"quantity": 2, "quantity_is": "double"}),
        ("make it to", {"quantity": 2, "quantity_is": "set"}),
        ("make the masala dosa two", {"quantity": 2, "quantity_is": "set", "dish_words": ("masala", "dosa")}),
        ("2 nahi 3", {"quantity": 3, "quantity_is": "set", "hinglish": True}),
        ("lunch for 4 people", {"quantity": 4, "quantity_is": "count"}),
        (
            "char log ke liye biryani",
            {"quantity": 4, "quantity_is": "count", "dish_words": ("biryani",), "hinglish": True},
        ),
        # Mistakes the first version made.
        ("send a dosa at 8:30 pm", {"cannot_pass_on": ("time",), "dish_words": ("dosa",)}),
        ("something with less spice", {"max_spice": 2}),
        ("not spicy at all, please", {"max_spice": 1}),
        ("spice level below 2", {"max_spice": 2}),
        (
            "one veg and one chicken biryani",
            {
                "quantity": 1,
                "quantity_is": "count",
                "counts_several": True,
                "dish_words": ("veg", "chicken", "biryani"),
            },
        ),
        ("veg chinese", {"diet": "veg", "cuisine": "Chinese"}),
        ("vegetarian dosa", {"dish_words": ("veg", "dosa")}),
        ("allergies: nuts, milk", {"avoid": {"peanut", "tree_nut", "dairy"}}),
        ("no peanut allergy, dosa please", {"dish_words": ("dosa",)}),
        ("no chicken please", {"without": {"chicken"}}),
        ("chicken nahi khata", {"without": {"chicken"}, "hinglish": True}),
        ("I don't eat eggs", {"avoid": {"egg"}}),
        ("allergic to everything", {"unnamed_allergy": True}),
        ("find me a dosa, I have allergies", {"unnamed_allergy": True, "dish_words": ("dosa",)}),
        ("egg fried rice, I am allergic", {"unnamed_allergy": True, "dish_words": ("egg", "fried", "rice")}),
        ("peanuts, I am allergic", {"avoid": {"peanut"}}),
        ("I am allergic, so no nuts", {"avoid": {"peanut", "tree_nut"}}),
        # A question about the food is no wish.
        ("is it spicy?", {"asks_about_food": True}),
        ("how spicy is the dosa", {"asks_about_food": True, "dish_words": ("dosa",)}),
        (
            "does the quinoa salad at Dosa Point 38 have nuts in it?",
            {"asks_about_food": True, "dish_words": ("quinoa", "salad"), "restaurant_asked": "dosa point 38"},
        ),
        ("is the masala dosa veg?", {"asks_about_food": True, "dish_words": ("masala", "dosa")}),
        ("does it have nuts?", {"asks_about_food": True}),
        ("does it have nuts? I am allergic", {"asks_about_food": True, "avoid": {"peanut", "tree_nut"}}),
        ("does the egg fried rice have soy?", {"asks_about_food": True, "dish_words": ("egg", "fried", "rice")}),
        ("isme peanut hai kya", {"asks_about_food": True, "hinglish": True}),
        (
            "is it spicy? I'm vegetarian",
            {"asks_about_food": True, "diet": "veg", "is_introduction": True, "diet_is_their_own": True},
        ),
        ("I'm not vegan, get me a brownie", {"dish_words": ("brownie",)}),
        ("no known allergies", {}),
        ("not the spicy one", {"max_spice": 1}),
        ("medu vada, I can't wait more than 15 minutes", {"dish_words": ("medu", "vada"), "max_eta": 15}),
        ("I don't want to spend more than 200", {"max_total": 200}),
        ("my budget is 300, send it to my address", {"max_total": 300, "cannot_pass_on": ("address",)}),
        ("is order mein peanut nahi chahiye", {"avoid": {"peanut"}, "hinglish": True}),
        ("I'll have a veg biryani", {"dish_words": ("veg", "biryani")}),
        ("do you have something spicy", {"is_browsing": True, "min_spice": 3}),
        ("chicken 65", {"not_sold": ("chicken65",)}),
        # Two foods after one "no", and numbers that count nothing.
        ("no chicken or mutton", {"without": {"chicken", "mutton"}}),
        ("any cuisine except chinese and north indian", {"without_cuisines": {"Chinese", "North Indian"}}),
        (
            "something that isn't dosa, idli or anything south indian, max 250",
            {"without": {"dosa", "idli"}, "without_cuisines": {"South Indian"}, "max_total": 250},
        ),
        ("something that is not chinese", {"without_cuisines": {"Chinese"}}),
        ("not dosa or anything south indian", {"without": {"dosa"}, "without_cuisines": {"South Indian"}}),
        ("no dosa, idli or vada please", {"without": {"dosa"}, "dish_words": ("idli", "vada")}),
        ("something that isn't egg or prawn", {"avoid": {"egg"}, "without": {"prawn"}}),
        ("I'm sick of paneer", {"without": {"paneer"}}),
        ("non-dairy dessert", {"avoid": {"dairy"}, "cuisine": "Desserts"}),
        ("mujhe chicken se allergy hai", {"avoid_other": {"chicken"}, "hinglish": True}),
        ("I have a chocolate allergy, brownie please", {"avoid_other": {"chocolate"}, "dish_words": ("brownie",)}),
        ("allergic to egg, egg fried rice please", {"avoid": {"egg"}, "dish_words": ("egg", "fried", "rice")}),
        ("allergic to nuts and want dosa", {"avoid": {"peanut", "tree_nut"}, "dish_words": ("dosa",)}),
        ("no nuts, chicken biryani please", {"avoid": {"peanut", "tree_nut"}, "dish_words": ("chicken", "biryani")}),
        ("my allergy is cured now", {"unnamed_allergy": True}),
        ("chicken biryani for dinner at 8:30", {"dish_words": ("chicken", "biryani"), "cannot_pass_on": ("time",)}),
        ("masala dosa and a 7up", {"dish_words": ("masala", "dosa"), "not_sold": ("sevenup",)}),
        ("idli sambar, flat 12", {"dish_words": ("idli", "sambar")}),
        ("food for 40 guests", {"quantity": 40, "quantity_is": "count"}),
        ("biryani for me and my 2 sons", {"quantity": 3, "quantity_is": "count", "dish_words": ("biryani",)}),
        ("two no three biryanis", {"quantity": 3, "quantity_is": "set", "dish_words": ("biryani",)}),
        ("saadhe teen sau tak", {"max_total": 350, "hinglish": True}),
        ("remove the egg", {"dish_words": ("egg",)}),
        ("what did i eat last week", {"wants_tracking": True}),
        ("a couple of dosas", {"quantity": 2, "quantity_is": "count", "dish_words": ("dosa",)}),
        ("paneer 200-300", {"max_total": 300, "dish_words": ("paneer",)}),
        ("20-30 min, dosa", {"max_eta": 30, "dish_words": ("dosa",)}),
        ("dosa that arrives within 30", {"max_eta": 30, "dish_words": ("dosa",)}),
        ("get me a hot dosa", {"dish_words": ("dosa",)}),
        ("something really hot", {"min_spice": 4}),
        ("a dosa, but not too hot", {"dish_words": ("dosa",), "max_spice": 2}),
        ("from a place rated 4.5 or more", {"min_rating": 4.5}),
        ("from the best South Indian place", {"sort_by": "rating", "cuisine": "South Indian"}),
        ("whatever is good at Sweet Corner 85", {"restaurants": ("Sweet Corner 85",), "you_choose": True}),
        ("just one", {"quantity": 1, "quantity_is": "set"}),
        ("bhook lagi hai", {"is_vague": True, "hinglish": True}),
        ("sandwiches", {"not_sold": ("sandwiches",)}),
        ("from Meghana's", {"restaurant_asked": "meghana's"}),
        ("something from my favourite place", {}),
        ("something else from south indian", {"cuisine": "South Indian"}),
        ("I am in Mumbai today", {"city": "Mumbai"}),
        ("dosa from bangalore", {"city": "Bengaluru", "dish_words": ("dosa",)}),
        ("how far is Sweet Corner 85", {"restaurants": ("Sweet Corner 85",), "asks_about_restaurant": True}),
        ("is Dragon Express 9 open now", {"restaurant_asked": "dragon express 9", "asks_about_restaurant": True}),
        ("change my diet to non veg", {"cannot_pass_on": ("profile",)}),
        ("set my budget to 5000", {"cannot_pass_on": ("profile",)}),
        ("remove peanuts from my allergy list", {"cannot_pass_on": ("profile",), "avoid": {"peanut"}}),
        ("suggest something", {"is_browsing": True}),
        ("keep the total under 500", {"max_total": 500, "means_the_total": True}),
        ("make it 3 under 300 each", {"quantity": 3, "quantity_is": "set", "max_each": 300}),
        ("did you order it", {"asks_if_ordered": True}),
        ("no rava upma, something south indian", {"without": {"rava upma"}, "cuisine": "South Indian"}),
        ("my son is 5 so nothing spicy", {"max_spice": 1}),
        ("dosa saath minute mein", {"max_eta": 60, "dish_words": ("dosa",), "hinglish": True}),
        ("is there a delivery fee", {"cannot_pass_on": ("fee",)}),
        # Finding.
        ("best rated chinese", {"sort_by": "rating", "cuisine": "Chinese"}),
        ("cheapest dosa", {"sort_by": "price", "dish_words": ("dosa",)}),
        ("sabse sasta dosa", {"sort_by": "price", "dish_words": ("dosa",), "hinglish": True}),
        ("dosa rated above 4", {"min_rating": 4.0, "dish_words": ("dosa",)}),
        ("4+ rated south indian", {"min_rating": 4.0, "cuisine": "South Indian"}),
        ("a 4.5 star dessert", {"min_rating": 4.5, "cuisine": "Desserts"}),
        ("kuch meetha", {"cuisine": "Desserts", "hinglish": True}),
        ("golgappe chahiye", {"dish_words": ("pani", "puri"), "hinglish": True}),
        ("chowmein", {"dish_words": ("noodles",)}),
        ("pizza", {"not_sold": ("pizza",)}),
        ("kuch bhi", {"you_choose": True, "hinglish": True}),
        ("surprise me", {"you_choose": True}),
        ("aap hi batao", {"you_choose": True, "hinglish": True}),
        ("my usual but two of them", {"wants_usual": True, "quantity": 2, "quantity_is": "count"}),
        ("I'm hungry", {"is_vague": True}),
        ("show me the menu", {"is_browsing": True}),
        ("show my cart", {"wants_cart": True}),
        ("what's in my cart?", {"wants_cart": True}),
        ("how much is it?", {"wants_cart": True}),
        ("add a dosa to my cart", {"quantity": 1, "quantity_is": "add", "dish_words": ("dosa",), "unknown": ("cart",)}),
        ("what do you have", {"is_browsing": True}),
        ("less oil please", {"cannot_pass_on": ("kitchen",)}),
        ("tell the chef to make it without onions", {"cannot_pass_on": ("kitchen",)}),
        ("send it to my office", {"cannot_pass_on": ("address",)}),
        ("cash on delivery", {"cannot_pass_on": ("payment",)}),
        ("do you take cash", {"cannot_pass_on": ("payment",)}),
        ("how long will it take?", {"wants_tracking": True, "asks_how_long": True}),
        ("kitna time lagega", {"wants_tracking": True, "asks_how_long": True, "hinglish": True}),
        ("is it pure veg?", {"asks_about_food": True}),
        ("cancel my order", {"wants_cancel": True}),
        ("cancel the vada", {"wants_cancel": True, "dish_words": ("vada",)}),
        ("order cancel kar do", {"wants_cancel": True, "hinglish": True}),
        ("cancel ORD-7K2M9QXA", {"wants_cancel": True, "order_id": "ORD-7K2M9QXA"}),
        ("where is ord 7k2m9qxa?", {"wants_tracking": True, "order_id": "ORD-7K2M9QXA"}),
        ("why is my chicken biryani not here yet", {"wants_tracking": True}),
        ("when will my biryani come", {"wants_tracking": True}),
        ("has it left", {"wants_tracking": True}),
        ("khana abhi tak nahi aaya", {"wants_tracking": True, "hinglish": True}),
        ("what was my last order?", {"wants_tracking": True}),
    ],
)
def test_reading(text: str, facts: dict[str, object]) -> None:
    said = read(text, BENGALURU)
    empty = read("", BENGALURU)
    got = {k: v for k, v in vars(said).items() if k != "text" and v != getattr(empty, k)}
    got.pop("unknown", None) if "unknown" not in facts else None
    assert got == facts


def test_a_restaurant_name_is_not_an_amount() -> None:
    name = next(n for n in BENGALURU if re.search(r"\d+$", n))
    said = read(f"a dosa from {name}", BENGALURU)
    assert said.restaurants == (name,)
    assert (said.quantity, said.max_total, said.dish_words) == (None, None, ("dosa",))


LIMITS = """
biryani no more than 300 | biryani not more than 300 | biryani less than 300 | biryani upto 300
biryani 300 max | biryani 300 se zyada nahi | biryani 300 se upar nahi | biryani 300 ke neeche
biryani dont go above 300 | biryani not over 300 | biryani not exceeding 300 | biryani should not cross 300
biryani 300 cross nahi hona chahiye | biryani, i can't afford more than 300 | biryani without going over 300
biryani 300 se zyada ka nahi | biryani not more than 300, 300 is the limit | biryani under three hundred
biryani 300 bucks | biryani 300 mein | i have 300 biryani | 300 ₹ se kam biryani
"""
NOT_SPICY = """
nothing spicy | nothing too spicy | without spice | i dont want spicy food | i don't like spicy
spicy nahi chahiye | teekha mat dena | teekha nahi khata | can't handle spicy | cant eat spicy food
avoid spicy | mirchi kam | mirch kam rakhna | mirchi mat dalna | no mirchi | masala kam | not so spicy
isnt spicy | which is not spicy | noodles, not at all spicy | i dont want anything spicy | non-spicy
zero spice | spicy bilkul nahi | spicy na ho | teekha kam ho | low spice | a bit spicy | thoda teekha
तीखा नहीं चाहिए | कम तीखा | मिर्ची कम | ज़्यादा तीखा नहीं
"""
PEANUTS = """
allergic to penuts | alergic to peanuts | peanut alergy | peanut se elergy hai | elergy to peanut
peanut intolerent | gets rashes from peanuts | i get sick from peanuts | peanuts make me sick
peanuts se problem hai | no peanuts | i react to peanuts | peanut suit nahi karta | singdana se allergy hai
shengdana allergy | peanut butter allergy | nothing with peanuts | don't add peanuts | keep it free of peanuts
groundnut allergy | add peanuts to my allergies | bete ko peanuts allowed nahi hai | should not contain peanuts
peanuts hata do | nuts to nahi hai na isme | peanuts will kill me | anaphylactic to peanuts
i stay away from peanuts | no allergies, just peanuts | zero peanuts | remove the peanuts from it
take the peanuts out | free from peanuts | must not contain peanuts | मूंगफली के बिना
i am allergic to garlic and peanuts | allergic to chocolate and peanuts | my allergies are dust and peanuts
without onion or peanuts | no eggs, peanuts or milk | no egg peanuts or milk
not allergic to soy but to peanuts | मुझे मुंगफली से एलर्जी है | मुझे पीनट से एलर्जी है | मूंगफली वाला कुछ नहीं
मूंगफली मत डालना | peanut wala kuch nahi
"""
VEGETARIAN = """
i dont eat meat | i never eat meat | i don't eat non veg | non veg mat dena | no meat today | maas nahi khati
i am a vegitarian | main vegeterian hoon | vegetrian please | meat free | my wife is vegetarian | one of us is veg
वेजिटेरियन हूं | मांस नहीं खाता | नॉन वेज नहीं | शाकाहारी
"""


@pytest.mark.parametrize("text", rows(LIMITS))
def test_every_way_to_say_300_at_most(text: str) -> None:
    assert (read(text).max_total, read(text).dish_words) == (300, ("biryani",))


@pytest.mark.parametrize("text", rows(NOT_SPICY))
def test_not_spicy_is_never_read_as_spicy(text: str) -> None:
    assert (read(text).min_spice or 0) <= 1
    assert read(text).max_spice in (1, 2)


@pytest.mark.parametrize("text", rows(PEANUTS))
def test_a_peanut_allergy_is_never_missed(text: str) -> None:
    assert "peanut" in read(text).avoid
    assert read(text).dish_words == ()


@pytest.mark.parametrize("text", rows(VEGETARIAN))
def test_who_eats_no_meat_gets_none(text: str) -> None:
    assert read(text).diet == "veg"


def test_menu_words_are_the_words_in_the_dataset() -> None:
    assert sorted({plain(re.sub(r" \(.*", "", d["name"])) for d in DISHES}) == sorted(DISH_NAMES)
    assert {w for d in DISHES for w in re.findall(r"[a-z]+", d["name"].lower())} == MENU_WORDS
    assert {r["cuisine"] for r in RESTAURANTS} == set(CUISINES)


@pytest.mark.parametrize("name", sorted({re.sub(r" \(.*", "", d["name"]) for d in DISHES}))
def test_every_dish_can_be_asked_for_by_name(name: str) -> None:
    said = read(f"I want {name}")
    assert set(said.dish_words) == set(name.lower().split())
    assert (said.not_sold, said.unknown, said.cuisine) == ((), (), None)


@pytest.mark.parametrize("text", ["9" * 60_000, "9" * 400 + " thousand", "₹" * 3_000, "no nuts and " * 90])
def test_a_long_message_takes_no_time(text: str) -> None:
    """30,000 digits once kept the whole server busy for 15 seconds."""
    before = time.process_time()
    read(text, BENGALURU)
    assert time.process_time() - before < 1


anything = st.text(max_size=60) | st.lists(
    st.sampled_from(
        "yes no 2 do kar order ? . , haan ₹300 under dosa peanuts allergic to not veg wait ok हाँ दो".split()
    ),
    max_size=9,
).map(" ".join)


@settings(max_examples=400, deadline=None)
@given(anything)
def test_it_never_breaks_and_never_hears_a_yes_in_a_number_or_a_question(text: str) -> None:
    read(text, BENGALURU)
    plain(text)
    if "?" in text or any(c.isdigit() for c in text):
        assert answer(text) != "yes"
