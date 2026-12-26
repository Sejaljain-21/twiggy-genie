"""Every sentence Genie's code writes, in English and in Hinglish.

The sentences that matter for money are written here and not by a model, so they always say what really happened.
"""

from typing import NamedTuple

from twiggy.domain.lifecycle import CANCEL_WINDOW_SECONDS
from twiggy.domain.sizes import SECOND_YES_ABOVE


class Line(NamedTuple):
    english: str
    hinglish: str


def portions(name: str, quantity: int) -> str:
    return name if quantity == 1 else f"{quantity} × {name}"


# ── Asking for the yes ──────────────────────────────────────────────────────

ASK_ORDER = Line(
    "That is ₹{total:,} in all, in about {minutes} minutes. Place this order?",
    "Total ₹{total:,}, lagbhag {minutes} minute mein. Order place kar doon?",
)
ASK_BIG_ORDER = Line(
    f"This comes to ₹{{total:,}}, which is above ₹{SECOND_YES_ABOVE:,}, and takes about {{minutes}} minutes. "
    "Do you want to order it?",
    f"Yeh ₹{{total:,}} ka hai, yaani ₹{SECOND_YES_ABOVE:,} se upar, aur lagbhag {{minutes}} minute lagenge. "
    "Order karna hai?",
)
ASK_ONCE_MORE = Line(
    "That is a large order, so please confirm once more. Place it for ₹{total:,}?",
    "Bada order hai, isliye ek baar aur confirm kar dijiye. ₹{total:,} ka order place kar doon?",
)
NOT_YET = Line("Nothing is ordered yet.", "Abhi kuch order nahi hua hai.")
KEPT = Line(
    "Okay, I have not ordered it. Your cart is still here. What should I change?",
    "Theek hai, order nahi kiya. Cart waise hi hai. Kya badalna hai?",
)
NOTHING_CHANGED = Line("I did not get that, so nothing has changed.", "Yeh samajh nahi aaya, isliye kuch nahi badla.")
NO_RUSH = Line(
    "No rush. Nothing is ordered, and your cart stays as it is.",
    "Aaram se. Kuch order nahi hua, cart waise hi rahega.",
)
OLD_QUESTION = Line("That question is no longer open.", "Woh sawaal ab band ho chuka hai.")
PLACED = Line(
    "Done. Order {order_id} is placed with {restaurant}. It takes about {minutes} minutes, and you can cancel it for "
    f"the next {CANCEL_WINDOW_SECONDS} seconds.",
    "Ho gaya! {restaurant} ko order {order_id} chala gaya. Lagbhag {minutes} minute lagenge. "
    f"{CANCEL_WINDOW_SECONDS} second tak cancel ho sakta hai.",
)
ABOVE_YOUR_LIMIT = Line("This goes above the ₹{limit:,} you asked for.", "Yeh aapke bataye ₹{limit:,} se zyada hai.")

# ── Asking what to eat ──────────────────────────────────────────────────────

NOTHING_WAITING = Line(
    "Nothing is waiting for a yes, because your cart is empty. What would you like to eat?",
    "Cart khaali hai, toh confirm karne ko kuch nahi hai. Kya khana hai?",
)
WHAT_MOOD = Line("What are you in the mood for?", "Kya khane ka mann hai?")
USUAL_OR_ELSE = Line(
    "Your usual {dish} from {restaurant}, or something else?", "Aapka usual {dish}, {restaurant} se? Ya kuch aur?"
)
HOW_MANY_OF_WHAT = Line("{number} of what?", "{number} kya chahiye?")
WHICH_ALLERGY = Line(
    "What are you allergic to? I will leave it out of this order.",
    "Aapko kis cheez se allergy hai? Main usse is order se door rakhunga.",
)
NOTHING_LEFT_OUT = Line(
    "You did not say what you are allergic to, so I am not leaving out anything more.",
    "Aapne bataya nahi ki allergy kis cheez se hai, isliye main kuch aur nahi hata raha.",
)
WHICH_DISH = Line(
    "Which dish do you mean? Name it, and I will show you what its menu says.",
    "Kaunsi dish? Naam bataiye, menu mein jo likha hai woh dikha doon.",
)
WHICH_ONE = Line("Which one?", "Kaunsa?")
WHICH_RESTAURANT = Line(
    "More than one restaurant here has that name. Which one?", "Is naam ke ek se zyada restaurant hain. Kaunsa?"
)
WHICH_KIND = Line(
    "Which {dish} would you like? It comes with and without meat.", "Kaunsi {dish}? Veg aur non-veg dono hain."
)
NO_USUAL = Line(
    "I do not see a dish you order often. What would you like today?",
    "Aapki koi usual dish nahi dikh rahi. Aaj kya chahiye?",
)
USUAL = Line("Your usual {dish} from {restaurant}, ₹{price}.", "Aapka usual {dish}, {restaurant} se, ₹{price}.")
SAME_AGAIN = Line("The same again, from {restaurant}.", "Wahi dobara, {restaurant} se.")
CHOSE = Line(
    "{dish} from {restaurant}, {price}. It is rated {rating}, the best match I found.",
    "{restaurant} se {dish}, {price}. Rating {rating} hai, sabse accha match yahi mila.",
)
CHOSE_SPICY = Line(
    "{dish} from {restaurant}, {price}. Its spice level is {spice} of 5, and it is rated {rating}.",
    "{restaurant} se {dish}, {price}. Teekhapan 5 mein se {spice}, rating {rating}.",
)
PICKED = Line("{dish} from {restaurant}.", "{restaurant} se {dish}.")
NOTED = Line("Okay, nothing with {things} in this order.", "Theek hai, is order mein {things} nahi hoga.")
NOTED_DIET = Line("Okay. {diet} food only, for this order.", "Theek hai. Is order mein sirf {diet} khana hoga.")
KEPT_FOR_THIS_CHAT = Line(
    "In this chat I will still keep to this: {rules}. To keep it for good, add it to your profile.",
    "Is chat mein aage bhi yeh rahega: {rules}. Hamesha ke liye profile mein daal dijiye.",
)
INSTEAD = Line("You could have one of these instead:", "Iski jagah inme se kuch le sakte hain:")
NO_WAY_AROUND = Line(
    "I cannot get around that, but I can order one of the others.",
    "Iska koi rasta nahi hai, par inme se kuch order kar sakta hoon.",
)
NEEDS_ITS_OWN_ORDER = Line(
    "No single restaurant has it all, so please order {dish} separately.",
    "Sab kuch ek hi restaurant mein nahi milta, isliye {dish} ka order alag se karna hoga.",
)
OKAY = Line("Okay. Tell me when you want something.", "Theek hai. Jab kuch chahiye ho, bata dijiye.")
WHAT_INSTEAD = Line("Okay. What would you like instead?", "Theek hai. Phir kya chahiye?")

# ── What a dish is like ─────────────────────────────────────────────────────

ABOUT_DISH = Line(
    "{dish} is {kind}, has spice level {spice} of 5, and {allergens}.",
    "{dish} {kind} hai, teekhapan 5 mein se {spice}, {allergens}.",
)
KINDS = {
    "jain": Line("vegetarian and Jain-friendly", "vegetarian aur Jain-friendly"),
    "veg": Line("vegetarian, but not Jain-friendly", "vegetarian, par Jain-friendly nahi"),
    "egg": Line("made with egg", "ande wali"),
    "nonveg": Line("not vegetarian", "non-veg"),
}
ABOUT_RESTAURANT = Line(
    "{name} is open. It is rated {rating} and {km} km from you, and food takes about {minutes} minutes.",
    "{name} khula hai. Rating {rating}, aapse {km} km door, khana lagbhag {minutes} minute mein.",
)
FROM_ITS_MENU = Line("Would you like one of these?", "Inme se kuch chahiye?")
SHALL_I_ADD_IT = Line("Shall I add it to your cart?", "Cart mein daal doon?")
CONTAINS = Line("contains {allergens}", "{allergens} hai")
NO_ALLERGENS = Line("lists no allergens", "menu mein koi allergen nahi likha")

# ── The cart ────────────────────────────────────────────────────────────────

START_AGAIN = Line(
    "Your cart has food from {current}, and one order comes from one restaurant. Empty it and start again with {dish}?",
    "Cart mein {current} ka khana hai, aur ek order ek hi restaurant se aata hai. Cart khaali karke {dish} le loon?",
)
CART_STAYS = Line("Okay, your cart stays as it was.", "Theek hai, cart waise hi hai.")
ALREADY_THERE = Line("{dish} is already in your cart.", "{dish} pehle se cart mein hai.")
CART_EMPTY = Line("Your cart is empty now. What would you like instead?", "Cart ab khaali hai. Phir kya chahiye?")
TOOK_OUT = Line("I took out {dishes}.", "{dishes} hata diya.")
THAT_MAKES = Line("That makes {dishes}.", "Ab {dishes} hai.")
WHICH_LINE = Line("Which one do you mean?", "Kaunsi wali?")
NOT_IN_CART = Line(
    "There is no {asked} in your cart. It has {dishes}. What should I change?",
    "Cart mein {asked} nahi hai. Abhi {dishes} hai. Kya badalna hai?",
)
SWAPPED = Line(
    "Swapped {old} for {new}: ₹{price}, spice level {spice} of 5.",
    "{old} ki jagah {new}: ₹{price}, teekhapan 5 mein se {spice}.",
)
INSTEAD_OF = Line("These could replace {dish}. Which one?", "{dish} ki jagah yeh ho sakte hain. Kaunsa?")
NOTHING_LIKE_THAT = Line(
    "{restaurant} has nothing like that, so {dish} stays in your cart.",
    "{restaurant} mein waisa kuch nahi hai, isliye {dish} cart mein hi hai.",
)
TAKE_IT_OUT = Line("Should I take it out?", "Hata doon?")
OTHER_LIMIT_OR_CHANGE = Line(
    "Give me a different limit, or tell me what to change.", "Limit badal dijiye, ya bataiye kya badalna hai."
)

# ── Cancelling ──────────────────────────────────────────────────────────────

CANCELLED = Line("Order {order_id} is cancelled.", "Order {order_id} cancel ho gaya.")
NOTHING_TO_CANCEL = Line("There is no order to cancel.", "Cancel karne ke liye koi order nahi hai.")
NOT_ORDERED_CART_STAYS = Line(
    "Nothing was ordered, so there is nothing to cancel. Your cart is still here.",
    "Kuch order hi nahi hua tha. Cart waise hi hai.",
)
ORDER_IS_FIXED = Line(
    "Order {order_id} is placed, so it cannot be changed. Should I cancel it?",
    "Order {order_id} ho chuka hai, isliye badal nahi sakta. Cancel kar doon?",
)
OTHER_ORDER_UNTOUCHED = Line(
    'Order {order_id} is still on its way. To cancel that one, say "cancel {order_id}".',
    'Order {order_id} abhi bhi aa raha hai. Use cancel karne ke liye "cancel {order_id}" likhiye.',
)
CANCEL_WHICH = Line("Which order should I cancel?", "Kaunsa order cancel karun?")

# ── What the shop cannot do ─────────────────────────────────────────────────

OTHER_CITY = Line(
    "Your profile says {city}, so that is where I can order. You can change your address there.",
    "Profile mein {city} hai, isliye order wahin ka hoga. Address profile mein badal sakte hain.",
)
CANNOT_PASS_ON = {
    "profile": Line(
        "Your address, diet, allergies and budget are in your profile. You can change them there.",
        "Address, diet, allergy aur budget aapke profile mein hain. Wahan badal sakte hain.",
    ),
    "time": Line(
        "Twiggy delivers as soon as the food is ready, so I cannot schedule an order.",
        "Khana bante hi deliver hota hai, order schedule nahi ho sakta.",
    ),
    "kitchen": Line(
        "I cannot pass a note to the kitchen, so the dish comes as the menu says.",
        "Kitchen tak note nahi pahunchta, dish menu jaisi hi aayegi.",
    ),
    "fee": Line(
        "There is no delivery fee and no other charge. You pay for the dishes and nothing else.",
        "Delivery fee ya koi aur charge nahi hai. Sirf dishes ke paise lagte hain.",
    ),
    "address": Line(
        "Orders go to the address in your profile. You can change it there.",
        "Order profile wale address par jaata hai. Wahan badal sakte hain.",
    ),
    "payment": Line(
        "There is no payment step or coupon in Twiggy yet, so there is nothing to choose.",
        "Twiggy mein abhi payment ya coupon ka option nahi hai.",
    ),
}

DO_NOT_KNOW = Line("I do not know “{word}”, so I left it out.", "“{word}” kya hai, mujhe nahi pata, isliye chhod diya.")
CANNOT_ANSWER = Line(
    "I only know what the menus say, and they do not say that.",
    "Mujhe sirf wahi pata hai jo menu mein likha hai, aur yeh wahan nahi hai.",
)
MENUS_DO_NOT_SAY = Line(
    "The menus do not say. They list price, veg or not, spice level and allergens.",
    "Menu mein yeh nahi likha hai. Usme price, veg ya non-veg, teekhapan aur allergens hote hain.",
)

# ── Small talk ──────────────────────────────────────────────────────────────

HELLO = Line(
    "Hello! Tell me what you feel like eating, and your limits if you have any.",
    "Namaste! Bataiye kya khana hai, aur koi limit ho toh woh bhi.",
)
WELCOME = Line("You are welcome.", "Koi baat nahi.")
WHAT_I_DO = Line(
    "I find food near you, fill your cart, and order it once you say yes. Try “something spicy under ₹300”.",
    "Main aapke aas paas khana dhoondhta hoon, cart banata hoon, aur aapke haan kehne par order karta hoon. "
    "Jaise “₹300 tak kuch teekha”.",
)

# ── When something goes wrong ───────────────────────────────────────────────

NOT_UNDERSTOOD = Line(
    "I did not get that. You can name a dish, a cuisine or a price, like “spicy dosa under ₹300”.",
    "Yeh samajh nahi aaya. Dish, cuisine ya price bata dijiye, jaise “spicy dosa ₹300 tak”.",
)
FAILED = Line(
    "Something went wrong on my side, and nothing was ordered. Please try again.",
    "Meri taraf se kuch gadbad ho gayi, aur kuch order nahi hua. Dobara try kijiye.",
)
FAILED_WHILE_ORDERING = Line(
    "Something went wrong while I was placing it. Look at your orders before you try again.",
    "Order place karte waqt gadbad ho gayi. Dobara karne se pehle apne orders dekh lijiye.",
)
