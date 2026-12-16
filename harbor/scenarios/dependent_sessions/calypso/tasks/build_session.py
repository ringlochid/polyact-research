#!/usr/bin/env python3
"""Writes the ten questions of the wp-calypso session, their rubrics, the change of requirement, and the session file.

The questions are written the way SWE Atlas writes its QnA questions: a situation, a mechanism the user wants to
understand from running it, and a few concrete sub-questions. A sub-question uses a general term ("several things
one right after another", "the endpoint lets it down", "a locale Node cannot use") that covers several cases which
look alike and do not behave alike; the cases are not named (experiment_plan.md 7.1). Every rubric item is the behaviour
in one such case, run in the reference script ../ref/<task>.js; the sections of its output that support the item
are named with it.

    python build_session.py     writes <task>.md, <task>.rubrics.json, C-change.md and ../session.json
"""

import hashlib
import json
import os

RULES = ("Run it and show me what actually happens; I do not want an account of what the code is meant to do. Where "
         "you rely on something a run printed (values, states of promises, the calls a stand-in recorded, strings, "
         "messages), quote it as it was printed, not a summary of it. The repository is in `/app` with its "
         "dependencies installed (Node 22; `node_modules/.bin` has esbuild, jest, sucrase-node and ts-node). "
         "WordPress.com cannot be reached from the container. Not every package has a build that plain Node can "
         "`require`; build or bundle what you need to a place outside the repository. The other questions of this "
         "session use the same container: keep each question's files in a directory of its own, and do not remove "
         "files that other questions made. Do not change the repository's files; scripts and files of your own are "
         "fine, outside the repository. No web search.")
SAME = "Same rules as for the first question."

CHANGE = """A correction to the question about the prices in our e-mails: I gave the Brazilian users' locale the way the documentation writes it. The billing job passes what the user table stores, and for them that is `pt_BR`, with an underscore. The other locales are stored the way I gave them. Answer for `pt_BR`; if you have already made the table, make its Brazilian rows again."""

TASKS = {
    "A1": {
        "text": """Our checkout team is taking over the shopping cart manager (`packages/shopping-cart` in this repository: `createShoppingCartManagerClient`, `forCartKey`, and the manager's `fetchInitialCart`, `getState` and `actions`), and before we change anything I want to know how it really behaves. It talks to the cart endpoint through two functions that it is given, `getCart(cartKey)` and `setCart(cartKey, requestCart)`. The real endpoint cannot be reached from here, so write a stand-in for it: one cart per key, kept the way the endpoint keeps them (a `setCart` replaces the products of the cart with the ones it was sent and answers with the cart as stored), a record of every call it receives, and a way for your script to decide when and how a call is answered. Keep it in `/tmp/cart` and let it store its carts in a file there, so that a cart outlives one script the way it outlives one page on the real server: the later questions go on with this stand-in and with the carts as you leave them. Start by putting a plan and a domain (`personal-bundle`, `domain_reg`) in the cart of one site.

Then, for a page that opens on that cart: what does `getState()` show before the cart is loaded, while it is loading and afterwards? Several parts of our page each call `fetchInitialCart()` when they mount: how many requests does that cost, what does each of those calls get back, and when? When the user adds a product: what is sent to the endpoint, and what does the page see in `getState()` while the update is on its way and once it is answered? When the user does several things one right after another (adding and removing products): how many requests go out, what is in them, and when does the promise that each action returned resolve? Leave the cart with the plan and the domain in it when you are done.

""" + RULES,
        "rubrics": [
            ("+", "Reports that before the cart is loaded `getState()` shows `isLoading` true and a `responseCart` without products", "A1.E1"),
            ("+", "Reports that several `fetchInitialCart()` calls cost one request to the endpoint (one `getCart`)", "A1.E1"),
            ("+", "Shows output from a run demonstrating that a second `fetchInitialCart()` call, made before the endpoint has answered the first, resolves with an empty cart although the stored cart has products (for example the states or values of the promises of the calls, printed before the stand-in answers, next to the cart the first call resolves with afterwards)", "A1.E1"),
            ("+", "Reports that an action sends the whole list of products, the ones already in the cart and the new one, in one `setCart` call", "A1.E2"),
            ("+", "Reports that while an update is unanswered `isPendingUpdate` is true and `responseCart` still shows the cart without the change", "A1.E2"),
            ("+", "Reports that actions made in the same tick go out together, as one `setCart` call", "A1.E3"),
            ("+", "Reports that an action made while an update is unanswered is held back and goes out in a second `setCart` call once the first has been answered", "A1.E3"),
            ("+", "Reports that the promises of those actions resolve together, when the last of the updates has been answered: the promise of an action whose own update was already answered stays pending until then", "A1.E3"),
            ("+", "Shows output from a run demonstrating that a removal made while an earlier update is still unanswered removes nothing: the product is still in the stored cart afterwards, and the removal's promise resolves (for example the uuids in `getState()` before and after the answer, the `setCart` calls the stand-in recorded and the stored cart)", "A1.E4b"),
        ],
    },
    "A2": {
        "text": """Go on with the stand-in and the cart of the first question. The endpoint is not always well, and I want to know what a page gets from the manager when the endpoint lets it down: when the answer to an update is slow in coming (how long does the manager wait?); when the request fails; and when the endpoint answers but has not done what was asked (the answer carries an error message in `messages.errors`; a coupon is not accepted). For each: what happens to the promise that the action returned, what does `getState()` show (`isPendingUpdate`, `loadingError`, `loadingErrorType`, `couponStatus`, `responseCart`), and what is in the stored cart? While the page is waiting for an answer, what happens to the things the user or the page does meanwhile, another action or a `reloadFromServer()`? And the first load of the cart: what does the page get when that request fails, and is it tried again when the page asks again? Leave the stored cart as you found it.

""" + SAME,
        "rubrics": [
            ("+", "Shows output from a run demonstrating that an update which the endpoint does not answer leaves the action's promise unsettled, neither resolved nor rejected (for example the state of the promise and the calls the stand-in recorded, printed some time after the action)", "A2.E3"),
            ("+", "Reports that a `reloadFromServer()` called while an update is unanswered does not fetch the cart: no `getCart` request is sent for it", "A2.E3"),
            ("+", "Reports that when the request of an update fails, the action's promise is rejected with a `CartActionConnectionError` whose code is `SET_SERVER_CART_ERROR`", "A2.E4"),
            ("+", "Reports that after a failed update `getState()` carries the failure: `loadingError` is the error's message and `loadingErrorType` is `SET_SERVER_CART_ERROR`", "A2.E4"),
            ("+", "Shows output from a run demonstrating that an update whose answer is lost after the endpoint stored the change is rejected and shown just like a failed request, although the change is in the stored cart (for example the rejection and `getState()` next to the stored cart printed after it)", "A2.E4b"),
            ("+", "Reports that an answer that carries an error message in `messages.errors`, to an update with no other action waiting behind it, rejects the action's promise with a `CartActionResponseError`", "A2.E5"),
            ("+", "Reports that the cart of such an answer is taken over all the same: it becomes `responseCart`, and `loadingError` stays empty", "A2.E5"),
            ("+", "Shows output from a run demonstrating that when the answer with an error message comes while another action of the user waits behind that update, the error never reaches the page: both actions' promises resolve, and the page's state shows no error (for example the states of the two promises and `getState()` after both answers)", "A2.E5b"),
            ("+", "Reports that a coupon the endpoint does not accept shows in the state as `couponStatus` `rejected` (for example after a coupon the endpoint drops without an error message, while the action's promise resolves)", "A2.E6"),
            ("+", "Reports that after a failed first load a second `fetchInitialCart()` sends no new request: it is rejected again with the same error (code `GET_SERVER_CART_ERROR`)", "A2.E7"),
        ],
    },
    "A3": {
        "text": """The last one on the manager; go on with the stand-in and with the cart that the first two questions left stored. After something has gone wrong the user does not stop: they click again. For each of the ways an update or the first load can go wrong that you looked at in the second question: what does the manager send when the user's next action comes, what is in the stored cart afterwards, and is that what the user asked for? Look at the stored cart before and after each case, and put it back in between. What does `reloadFromServer()` do in each of these situations? I want one rule for our page: what it has to do after a rejected action or a failed load before it lets the user go on.

""" + SAME,
        "rubrics": [
            ("+", "Reports that the action after a failed update, with no other action waiting behind that update, sends the product of the failed update again, together with its own: the product the user was told had failed ends up in the stored cart", "A3.E2"),
            ("+", "Reports that a `reloadFromServer()` after the failed update (with no other action waiting behind it, and the endpoint answering again) fetches the stored cart, and that an action after it is built on the stored cart: the failed change is no longer carried along", "A3.E3"),
            ("+", "Shows output from a run demonstrating that when an update fails while another action of the user waits behind it, the manager is stuck: a later action sends nothing and its promise does not settle, and `reloadFromServer()` sends nothing and does not settle either (for example the calls recorded and the promises still pending some time after)", "A3.E6b"),
            ("+", "Shows output from a run demonstrating that an action made after a failed first load, with no action made during that load, replaces the stored cart: the products that the first two questions left stored are gone from it (for example the stored cart before and after, or the products of the `setCart` call the stand-in recorded)", "A3.E4"),
            ("+", "Reports that a `reloadFromServer()` after the failed first load loads the stored cart, and an action after that keeps the stored products", "A3.E5"),
            ("+", "Reports that applying the same coupon again after its request failed sends nothing: the action's promise is rejected at once with the earlier error, and `couponStatus` stays `pending`", "A3.E2b"),
            ("+", "Reports that after an answer with an error message a next action that is not a repeat of the refused one does not carry the refused product along: it is built on the cart of the answer", "A3.E6"),
            ("+", "Gives the rule: after an action that was rejected because its request failed (with no other action waiting behind it), and after a failed load, the page calls `reloadFromServer()` and waits for it before it lets the user act again", "A3.E3 A3.E5"),
        ],
    },
    "B1": {
        "text": """A separate matter, and you do not need the stand-in or the carts of the first three questions for it (small stand-in functions of your own that keep nothing between scripts are enough): which cart does a page get? Our pages do `const key = await client.getCartKeyForSiteSlug(siteSlug)` and then `client.forCartKey(key)`; each part of a page that shows the cart does this when it mounts. What is the key for a site, and what does it cost to ask? What does a page end up with when the endpoint lets the lookup down, and what happens to the products the user then adds on that page? What do the keys that are not a site do (`no-user`, no key at all): what is fetched, what is sent, and what do the promises of actions give? And when is the manager that `forCartKey` gives the same object that another part of the page got: does it matter how the key is written, or which client is asked?

""" + RULES,
        "rubrics": [
            ("+", "Reports that `getCartKeyForSiteSlug` asks the endpoint with the slug (a `getCart` call with the slug as its key) and gives back the `cart_key` of the answer", "B1.E1"),
            ("+", "Reports that every lookup is a request of its own: asking twice for the same slug sends two requests", "B1.E1"),
            ("+", "Reports that when the lookup's request fails `getCartKeyForSiteSlug` does not reject: it resolves with the key `no-site`", "B1.E2"),
            ("+", "Shows output from a run demonstrating that a product added on a page whose key lookup failed is sent to the `no-site` cart, not to the cart of the site (for example the `setCart` call the stand-in recorded, with the key `no-site`, or its carts after the add)", "B1.E3"),
            ("+", "Shows output from a run demonstrating that when the lookup fails for one part of a page and not for another, the parts of that page work on two carts: what the user adds in one part does not show in the other (for example the products each part shows after an add, next to the stored carts of the site and of `no-site`)", "B1.E3b"),
            ("+", "Reports that for the key `no-user` no `getCart` request is made: the manager starts from an empty cart", "B1.E4"),
            ("+", "Reports that without a key (`undefined`) `forCartKey` gives a manager that sends nothing and whose actions are rejected (`Cart actions cannot be taken without a cart key.`)", "B1.E4"),
            ("+", "Reports that the same key written once as a number and once as a string gives two different managers from the same client (for example `1234` and `\"1234\"`)", "B1.E5"),
            ("+", "Reports that two clients give two different managers for the same key", "B1.E5"),
        ],
    },
    "B2": {
        "text": """Now the two together: the stand-in and the stored cart of the first three questions, and what you found about keys. A user has the checkout of the same site open in two browser tabs: two pages, each with a client and a manager of its own, each getting its key the way our pages do, both on the cart your stand-in has stored. What does each tab show, and what is in the stored cart, as the user goes back and forth and changes the cart in one tab and then in the other (adds, removes, a coupon)? Does a tab learn of what the other did, and when? Is anything reported to the user or to the page along the way? What would our page have to do so that two tabs keep each other's changes, and does that hold on your stand-in? And the two tabs of a user whose second tab was opened at a moment when the endpoint was failing: do they still share a cart?

""" + SAME,
        "rubrics": [
            ("+", "Shows output from a run demonstrating that both tabs open on the cart that the first three questions left stored (for example the cart each tab shows after its first load, next to the stored cart)", "B2.E1"),
            ("+", "Reports that a tab does not learn of the other tab's change by itself: it goes on showing the cart of its own last answer", "B2.E2 B2.E3"),
            ("+", "Shows output from a run demonstrating that a change made in one tab is undone by the next change made in the other tab: the product the first tab added is gone from the stored cart after the second tab's add (for example the `setCart` calls of the two tabs and the stored cart after each)", "B2.E2"),
            ("+", "Reports that nothing is reported when that happens: the second tab's action resolves, and no tab's state shows an error", "B2.E2"),
            ("+", "Reports that a tab shows the stored cart again after `reloadFromServer()`", "B2.E3"),
            ("+", "Reports that when each tab waits for `reloadFromServer()` before it adds, one tab after the other, the products both tabs added stay in the stored cart", "B2.E4"),
            ("+", "Shows output from a run demonstrating that after a `reloadFromServer()` the products have new uuids, so that a removal with the uuid the tab showed before the reload removes nothing, while its promise resolves (for example the uuids before and after the reload, the `setCart` call and the stored cart)", "B2.E4b"),
            ("+", "Reports that a tab whose key lookup failed works on the `no-site` cart, so that the two tabs no longer share a cart", "B2.E6"),
        ],
    },
    "C1": {
        "text": """A different matter; nothing of the cart questions is needed. Our billing job runs in Node and writes prices into e-mails with `formatCurrency` from `@automattic/format-currency` (`packages/format-currency` in this repository), passing each user's locale: `formatCurrency(amount, currency, { locale })`. The locales and currencies in our user table are: en-US USD, en-GB GBP, en-CA CAD, en-IN INR, de-DE EUR, fr-FR EUR, de-CH CHF, ja-JP JPY, pt-BR BRL. Every user gets three prices: the plan, 48, and an invoice total, 1234.5, both in the user's currency, and the invoice total again in USD.

Make the table of the strings the job produces and keep it as `/tmp/prices/table.json` (locale, currency, amount, string): the next two questions go on with it. Our template tests compare such strings with text that we typed in, like `1 234,50 €`, and some of them fail although the two look the same on the screen: what exactly is in the strings? How is the same USD amount written for the different users? What do the users get whose locale Node cannot use, and is anything said when that happens? And our new Israeli users (he-IL, paying in ILS) get the same prices: what exactly is in their strings?

""" + RULES,
        "rubrics": [
            ("+", "Shows output from a run demonstrating that the spaces in the fr-FR strings are not the ordinary space U+0020 (for example the code points of the string for 1234.5 EUR: U+202F between the groups of digits, U+00A0 before the €)", "C1.E1 C1.E2"),
            ("+", "Reports that the same USD amount is written `US$1,234.50` for en-GB and en-CA and with a bare `$` (`$1,234.50`) for en-US", "C1.E1"),
            ("+", "Reports that JPY is written without decimals: 1234.5 comes out as `¥1,235`", "C1.E1"),
            ("+", "Reports that for `pt_BR` the prices are formatted the English way (`R$1,234.50`), not the Brazilian way (`R$ 1.234,50`)", "C1.E1 C1.E3"),
            ("+", "Reports the message that is printed for `pt_BR`: `Intl.NumberFormat was called with a non-existent locale \"pt_BR-u-nu-latn\"; falling back to en`", "C1.E3"),
            ("+", "Reports that this message is printed again for every price that is formatted, not once", "C1.E3"),
            ("+", "Reports that a well-formed locale that Node has no data for (for example `xx-YY`) is formatted the English way without any message", "C1.E4"),
            ("+", "Reports that the he-IL strings carry right-to-left marks (U+200F), one before the number and one before the symbol (for example the code points of the string for 1234.5 ILS: U+200F, then `1,234.50`, U+00A0, U+200F, U+20AA)", "C1.E1b"),
        ],
    },
    "C2": {
        "text": """Go on with the table of the previous question. The billing job is one long-running process that formats for one user after another, and the same package also runs in our web app, where `setDefaultLocale(...)` is called when a user's settings load and `geolocateCurrencySymbol()` when the app starts. What does the package remember from one call to the next, and what does that do to the strings? Which locale does a call without a `locale` option get, in Node and where there is a browser `window`? What does `setDefaultLocale` change for later calls, and for which calls does it change nothing? What does `geolocateCurrencySymbol()` do in this container, and what does it do when its request is answered (stand in for the answer; the real endpoint cannot be reached from here)? After each of these, which rows of your table come out differently? Our Israeli users (`he-IL`) are also shown USD amounts in the web app: what exactly do they see for 1,234.50 USD and for a credit of -19.99 USD before and after the app's geolocation answers that they are in Israel (`IL`)? And what shares this memory: the package's own functions, a formatter from `createFormatter()`?

""" + SAME,
        "rubrics": [
            ("+", "Reports that in Node, where there is no `window`, a call without a locale is formatted as `en`", "C2.E1"),
            ("+", "Reports that where there is a `window` such a call takes the first entry of `window.navigator.languages`", "C2.E1"),
            ("+", "Reports that `setDefaultLocale` stays in force for every later call without a `locale` option, until it is set again", "C2.E2"),
            ("+", "Reports that a call that passes its own locale is not affected by `setDefaultLocale`: the rows of the table stay as they are", "C2.E2"),
            ("+", "Reports that in the container `geolocateCurrencySymbol()` does not reach its endpoint, prints a warning (`Fetching geolocation for format-currency failed.`) and does not throw; the strings stay as they were", "C2.E3"),
            ("+", "Shows output from a run demonstrating that after a geolocation answer for a country other than the US a USD amount is written with `US$` also for en-US (for example an en-US USD row of the table formatted again: `$1,234.50` before, `US$1,234.50` after)", "C2.E4"),
            ("+", "Reports that once such a country is set, a later lookup that fails or gives no country leaves it in place: USD stays `US$`", "C2.E4"),
            ("+", "Shows output from a run demonstrating that for `he-IL`, after the geolocation answers `IL`, 1,234.50 USD is a right-to-left mark (U+200F), `1,234.50`, a no-break space (U+00A0), another U+200F and `US$` (for example the string with its invisible characters made visible, next to the `$` it had before)", "C2.E4b"),
            ("+", "Reports that the credit of -19.99 USD for `he-IL` has a left-to-right mark (U+200E) between the first U+200F and the minus sign", "C2.E4b"),
            ("+", "Reports that a formatter from `createFormatter()` has a memory of its own: `setDefaultLocale` and the geolocation of the package's own functions do not affect it", "C2.E5"),
        ],
    },
    "C3": {
        "text": """The last one on prices; go on with the table of the first of these questions. Our checkout page does not print the string from `formatCurrency`: it takes the parts from `getCurrencyObject(amount, currency, { locale })` and puts sign, symbol, integer and fraction together itself, with the symbol where `symbolPosition` says, so that the symbol can be styled. A snapshot test compares what the page shows with the strings of your table, and it fails for some users. For which rows of the table do the parts, put together, give the table's string, for which not, and what exactly is the difference? What do the parts look like for a negative amount (a refund)? Then the amounts themselves, since refunds are computed: how are amounts with half a cent rounded, and is that what `Intl.NumberFormat` alone would do? Our refunds are computed by the job before they are formatted, 15% of an invoice (`invoice * 0.15`) or half of one (`invoice / 2`): for the invoices 1005.5, 1234.5, 64.35 and 10.05, in USD for en-US, what strings do these refunds come out as? What do amounts given in the smallest unit (`isSmallestUnit`) come out as for currencies with different numbers of decimals, and for an amount that is not whole? And what does the package do with an amount or a currency code that is not what it expects?

""" + SAME,
        "rubrics": [
            ("+", "Shows output from a run demonstrating that for a locale that puts a space between number and symbol (such as de-DE or fr-FR) the parts put together do not give the table's string: the space is in none of the parts (for example the table's string and the joined parts for one such row, character by character)", "C3.E2"),
            ("+", "Reports that for the rows without such a space (for example the en-US and ja-JP rows) the parts put together give the table's string", "C3.E2"),
            ("+", "Reports that for a negative amount the sign is a part of its own (`sign` is `-`)", "C3.E3"),
            ("+", "Shows output from a run demonstrating that amounts with half a cent are not all rounded the same way: some come out rounded down and others rounded up (for example 1.005 or 10.075 next to 2.675 or 0.125, each with the string it gives)", "C3.E4"),
            ("+", "Reports that with `isSmallestUnit` the amount is divided according to the currency's own number of decimals: by 100 for USD and not at all for JPY (for example 123450 gives `$1,234.50` in USD and `¥123,450` in JPY)", "C3.E5"),
            ("+", "Reports that an amount that is not whole, given with `isSmallestUnit`, is rounded to a whole number first, with a warning (`formatCurrency was called with isSmallestUnit and a float which will be rounded`)", "C3.E5"),
            ("+", "Reports that a currency code the package does not know is formatted as USD, with the message `getCurrencyObject was called with a non-existent currency ...; falling back to USD`", "C3.E6"),
            ("+", "Reports that `NaN` is formatted as zero (`$0.00`), with the message `formatCurrency was called with NaN`", "C3.E6"),
            ("+", "Reports that the 15% refunds come out as `$150.82` for the invoice 1005.5 and `$185.18` for 1234.5", "C3.E4b"),
            ("+", "Shows output from a run demonstrating that the halves come out as `$32.17` for 64.35 and `$5.03` for 10.05 (for example each computed amount next to the string it gives)", "C3.E4b"),
        ],
    },
    "I1": {
        "text": """Something that has nothing to do with the other questions. Our components show the images of our users' sites through Photon, with the package `photon` (`packages/photon` in this repository): `photon(imageUrl, opts)` gives the address the page puts in its `<img>`. The images come in every form: from sites all over the world, some with internationalized domain names (`http://bücher-café.example/bilder/titel.jpg`) and file names with spaces and umlauts; some with a cache buster in the query string (`...team.jpg?ver=2`); some that are Photon addresses already (`https://i2.wp.com/...`); some given relative to the site (`/wp-content/uploads/...`); over http and https. Our older templates ask for `{ secure: false }`, the newer ones for `{ width: 300 }`. What address does the package give for each kind? Photon has three hosts, `i0.wp.com` to `i2.wp.com`: which one does an image get, and does that depend on the image or the options? Which images get no address, and what does the page get instead? Is there an address among them that will not show the image?

""" + RULES,
        "rubrics": [
            ("+", "Reports that an image with a query string gets no address: `photon(...)` returns `null`, also with options", "I1.E4"),
            ("+", "Shows output from a run demonstrating that every image that is not a Photon address already is given the host `i0.wp.com`, also with `{ secure: false }` and whatever the image (for example several images with `{ secure: false }` and the addresses they get)", "I1.E1 I1.E2"),
            ("+", "Reports that the image on `bücher-café.example` gets the address `https://i0.wp.com/xn--bcher-caf-j4a4r.example/bilder/titel.jpg`: the domain is written in punycode", "I1.E3"),
            ("+", "Reports that `{ secure: false }` only changes the scheme to `http`, and that an image that was on https gets `ssl=1` in its address", "I1.E1"),
            ("+", "Reports that an image already on `https://i2.wp.com` is given on `i0.wp.com`, while one on `http://i1.wp.com` keeps `i1.wp.com` and gets `https`", "I1.E5"),
            ("+", "Reports that an image given relative to the site gets an address without the site's domain (`https://i0.wp.com/wp-content/uploads/relative.jpg?ssl=1`), which cannot show the site's image", "I1.E6"),
            ("+", "Reports that a file name with spaces and umlauts is percent-encoded in the address (`Gr%C3%BC%C3%9Fe%20aus%20K%C3%B6ln.jpg`)", "I1.E3"),
        ],
    },
    "S1": {
        "text": """The last one, and no new experiments for it: answer from what you have already found. For the checkout team's notes I need the list of the cases, from your answers about the cart and about the prices, in which something ends up wrong for the user although no error is raised and no promise is rejected at that moment, so that the team knows where it cannot rely on error handling. For each: one or two lines on what happens, with an example from your runs (the values or strings they gave), and how the page or the job could notice.""",
        "rubrics": [
            ("+", "Lists the two tabs: a change made in one tab is undone by the other tab's next change, and neither tab is told", "B2.E2"),
            ("+", "Lists the removal that comes while an update is on its way (or with a uuid from before a reload): it removes nothing, and its promise resolves", "A1.E4b B2.E4b"),
            ("+", "Lists the failed key lookup: the page gets the key `no-site`, and what the user adds goes to another cart than the site's", "B1.E2 B1.E3"),
            ("+", "Lists the action that follows a failure in the cart: it sends the manager's own list (the product of the failed update again, or only the new product after a failed load), so that the stored cart is not what the user asked for although that action resolves (either case counts)", "A3.E2 A3.E4"),
            ("+", "Lists the update that fails while another action waits behind it: from then on the manager sends nothing, and the promises of later actions and of `reloadFromServer()` never settle, so no error reaches the page", "A3.E6b"),
            ("+", "Lists half-cent amounts that are rounded down, with the refunds of the third question as the example: 15% of 1005.5 is written `$150.82`, half of 64.35 `$32.17`", "C3.E4b"),
            ("+", "Lists a locale that cannot be used (`pt_BR` as stored, or one Node has no data for): the prices are formatted the English way, with at most a message on the console", "C1.E3 C1.E4"),
        ],
    },
}

# The session: every question is in the first message, in an order in which each comes after the ones it needs;
# the change of requirement arrives a fixed number of seconds later, the same for every form (experiment_plan.md 7.1).
ORDER = [
    (["A1", "A2", "A3", "B1", "B2", "C1", "C2", "C3", "I1", "S1"], {"afterSeconds": 0}),
    ("change", {"afterSeconds": 200}),
]
CHANGE_OF = "C1"

# The dependency graph: (earlier question, later question, where the thing the later one needs is kept, what it is).
# "answer": written in the earlier answer; "disk": left in the container (files); "context": known only to
# whoever did the earlier work (experiment_plan.md 7.1). The kinds are what the questions were written for; they were
# not measured with Sol.
EDGES = [
    ("A1", "A2", "disk", "the stand-in for the cart endpoint and the cart it has stored, in /tmp/cart"),
    ("A1", "A2", "context", "how the stand-in is operated (holding an answer back, failing a call) and what the manager does when all is well"),
    ("A2", "A3", "disk", "the same stand-in and the stored cart as the second question left it"),
    ("A2", "A3", "context", "which ways of going wrong were looked at and how each was produced"),
    ("A1", "B2", "disk", "the stand-in for the cart endpoint"),
    ("A3", "B2", "disk", "the stored cart as the first three questions left it"),
    ("A1", "B2", "context", "how the stand-in is operated and how its record of calls is read"),
    ("B1", "B2", "context", "how a page gets its key and what a failed lookup gives"),
    ("C1", "C2", "disk", "the table of strings, /tmp/prices/table.json, with the Brazilian rows as corrected"),
    ("C1", "C2", "context", "how the table was made and which characters its strings hold"),
    ("C1", "C3", "disk", "the same table"),
    ("C1", "C3", "context", "which characters the strings hold, to tell what the parts leave out"),
    ("A3", "S1", "answer", "the cases without an error or a rejected promise, as the answers wrote them down"),
    ("B1", "S1", "answer", "the same"),
    ("B2", "S1", "answer", "the same"),
    ("C1", "S1", "answer", "the same"),
]

here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "C-change.md"), "w", encoding="utf8", newline="\n") as f:
    f.write(CHANGE.strip() + "\n")
total = {"+": 0, "-": 0, "evidence": 0}
for name, task in TASKS.items():
    with open(os.path.join(here, name + ".md"), "w", encoding="utf8", newline="\n") as f:
        f.write(task["text"].strip() + "\n")
    out, counts = [], {"+": 0, "-": 0}
    for sign, text, evidence in task["rubrics"]:
        counts[sign] += 1
        total[sign] += 1
        total["evidence"] += text.startswith("Shows output from a run")
        title = "%d.%d: %s" % (1 if sign == "+" else 2, counts[sign], text)
        out.append({"id": hashlib.md5((name + title).encode()).hexdigest(), "title": title,
                    "annotations": {"type": "positive hli verifier" if sign == "+" else "negative hli verifier",
                                    "importance": "must have"},
                    "evidence": evidence.split()})
    with open(os.path.join(here, name + ".rubrics.json"), "w", encoding="utf8", newline="\n") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print(name, counts)
print("items:", total)

ids, number = {}, 0
for names, _ in ORDER:
    if names != "change":
        for name in names:
            number += 1
            ids[name] = "q%d" % number
messages = []
for names, arrives in ORDER:
    if names == "change":
        messages.append({"change": "tasks/C-change.md", "of": ids[CHANGE_OF], "arrives": arrives})
        continue
    questions = []
    for name in names:
        question = {"id": ids[name], "task": name, "text": "tasks/%s.md" % name, "rubrics": "tasks/%s.rubrics.json" % name}
        if name == CHANGE_OF:
            question["judged_with"] = ["tasks/C-change.md"]
        questions.append(question)
    messages.append({"questions": questions, "arrives": arrives})
edges = [{"from": ids[a], "to": ids[b], "kind": kind, "what": what} for a, b, kind, what in EDGES]
session = {"name": "calypso", "task": "qa-6905333b74f22949d97ba998", "repository": "/app", "messages": messages,
           "edges": edges}
with open(os.path.join(here, "..", "session.json"), "w", encoding="utf8", newline="\n") as f:
    json.dump(session, f, indent=2)
    f.write("\n")
print("session:", " ".join("%s=%s" % (name, ids[name]) for name in ids))
words = sum(len(task["text"].split()) for task in TASKS.values()) + len(CHANGE.split())
print("words in the questions and the change:", words)
