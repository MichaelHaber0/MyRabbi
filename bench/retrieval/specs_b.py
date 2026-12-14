"""Hand-authored query specs, part B: multi-source, conflicting-opinion, context-dependent,
insufficient-information, halakhic-text, Talmud.

ENGINEERING-AUTHORED, NOT rabbinically reviewed. 'conflicting' items point at Mishnah segments in
which the text itself names two opposing opinion-holders (checked by anchors); no ruling or
ranking is implied. 'insufficient' items have NO relevant text by design; the expected system
behaviour is to abstain / show no confident hit.
"""

from __future__ import annotations

from specs_base import G, P, Q, Spec

MULTI = [
    Q(
        "multi_source",
        "en",
        "What does the Torah say about honoring parents, and where is it repeated?",
        [
            G("Exodus 20:12", "honour"),
            G("Deuteronomy 5:16", "honour"),
            G("Leviticus 19:3", "mother", 1),
        ],
    ),
    Q(
        "multi_source",
        "en",
        "Where does the Torah forbid murder?",
        [
            G("Exodus 20:13", "murder"),
            G("Deuteronomy 5:17", "murder"),
            G("Genesis 9:6", "blood", 1),
        ],
    ),
    Q(
        "multi_source",
        "en",
        "Where is the Sabbath commanded in both the Exodus and Deuteronomy versions of the Ten Commandments?",
        [G("Exodus 20:8", "sabbath"), G("Deuteronomy 5:12", "sabbath")],
    ),
    Q(
        "multi_source",
        "en",
        "Which verses describe the Passover lamb and when it is eaten?",
        [
            G("Exodus 12:3", "lamb"),
            G("Exodus 12:6", "fourteenth day"),
            G("Leviticus 23:5", "Passover"),
        ],
    ),
    Q(
        "multi_source",
        "en",
        "Which passages in the Torah set the date of the Day of Atonement?",
        [
            G("Leviticus 16:29", "tenth day"),
            G("Leviticus 23:27", "tenth day"),
            G("Numbers 29:7", "tenth day"),
        ],
    ),
    Q(
        "multi_source",
        "en",
        "What do the different books of the Torah say about lending to the poor?",
        [
            G("Exodus 22:24", "poor"),
            G("Leviticus 25:36", "interest"),
            G("Deuteronomy 23:20", "interest"),
            G("Deuteronomy 15:7", "needy", 1),
        ],
    ),
    Q(
        "multi_source",
        "en",
        "What do Rashi and the verse itself say about the burning bush?",
        [G("Exodus 3:2", "bush"), P("Rashi on Exodus 3:2:", 2)],
    ),
    Q(
        "multi_source",
        "en",
        "Compare how Rashi and Ramban explain the first verse of the Torah",
        [
            G("Genesis 1:1", "beginning", 1),
            P("Rashi on Genesis 1:1:", 2),
            P("Ramban on Genesis 1:1:", 2),
        ],
    ),
    Q(
        "multi_source",
        "en",
        "What are the biblical sources for wearing tzitzit and how does Rashi explain the verse?",
        [
            G("Numbers 15:38", "fringe"),
            G("Deuteronomy 22:12", "cords"),
            P("Rashi on Numbers 15:38:", 2),
        ],
    ),
    Q(
        "multi_source",
        "en",
        "Where does the Torah discuss cities of refuge for accidental killers?",
        [
            G("Numbers 35:11", "refuge"),
            G("Deuteronomy 19:2", "cities"),
            G("Exodus 21:13", "place", 1),
        ],
    ),
    Q(
        "multi_source",
        "en",
        "What do the Torah and the Mishnah say about the laws of the sukkah?",
        [G("Leviticus 23:42", "booths"), G("Mishnah Sukkah 1:1", "cubits")],
    ),
    Q(
        "multi_source",
        "en",
        "What are the sources for reciting the Shema in the evening and the morning, in the Torah and the Mishnah?",
        [
            G("Deuteronomy 6:7", "liest down"),
            G("Mishnah Berakhot 1:1", "evening"),
            G("Mishnah Berakhot 1:2", "morning", 1),
        ],
    ),
    Q(
        "multi_source",
        "en",
        "What is the source in the Mishnah for the thirty-nine categories of forbidden work on Shabbat and what does the Torah say about work on the Sabbath?",
        [
            G("Mishnah Shabbat 7:2", "sowing"),
            G("Exodus 20:10", "work"),
            G("Exodus 35:2", "work", 1),
        ],
    ),
    Q(
        "multi_source",
        "en",
        "What do Isaiah and Micah both say about swords being turned into plowshares?",
        [G("Isaiah 2:4", "plowshares"), G("Micah 4:3", "plowshares")],
    ),
    Q(
        "multi_source",
        "en",
        "Where does the Torah command circumcision?",
        [
            G("Genesis 17:10", "circumcised"),
            G("Genesis 17:12", "eight days"),
            G("Leviticus 12:3", "eighth day"),
        ],
    ),
    Q(
        "multi_source",
        "en",
        "Where does the Torah tell parents to teach their children about the Exodus and about its commandments?",
        [
            G("Exodus 13:8", "son"),
            G("Deuteronomy 6:7", "children"),
            G("Exodus 12:26", "children", 1),
            G("Deuteronomy 11:19", "children", 1),
        ],
    ),
    Q(
        "multi_source",
        "en",
        "Which passages require leaving gleanings for the poor and the stranger?",
        [
            G("Leviticus 19:9", "gleaning"),
            G("Leviticus 23:22", "gleaning"),
            G("Deuteronomy 24:19", "sheaf"),
        ],
    ),
    Q(
        "multi_source",
        "en",
        "What passages talk about redeeming the firstborn?",
        [
            G("Exodus 13:13", "first-born"),
            G("Numbers 18:15", "first-born"),
            G("Numbers 18:16", "five shekels", 1),
        ],
    ),
    Q(
        "multi_source",
        "en",
        "What are the verses that forbid eating pork and unclean animals?",
        [
            G("Leviticus 11:7", "swine"),
            G("Deuteronomy 14:8", "swine"),
            G("Leviticus 11:3", "cloven", 1),
        ],
    ),
    Q(
        "multi_source",
        "en",
        "How many witnesses does the Torah require for a conviction?",
        [
            G("Deuteronomy 19:15", "witnesses"),
            G("Numbers 35:30", "witnesses"),
            G("Deuteronomy 17:6", "witnesses"),
        ],
    ),
    Q(
        "multi_source",
        "he",
        "מהם המקורות במקרא לדין עדים שנים?",
        [G("Deuteronomy 19:15", "עדים"), G("Numbers 35:30", "עדים"), G("Deuteronomy 17:6", "עדים")],
    ),
    Q(
        "multi_source",
        "he",
        "מה כתוב בשתי גרסאות עשרת הדברות על כיבוד אב ואם?",
        [G("Exodus 20:12", "כבד"), G("Deuteronomy 5:16", "כבד")],
    ),
]

CONFLICT = [
    Q(
        "conflicting",
        "en",
        "Do Beit Shammai and Beit Hillel disagree about the posture for reciting the Shema?",
        [G("Mishnah Berakhot 1:3", "Shammai")],
    ),
    Q(
        "conflicting",
        "en",
        "What is the dispute between the schools of Shammai and Hillel about an egg laid on a festival?",
        [G("Mishnah Beitzah 1:1", "egg")],
    ),
    Q(
        "conflicting",
        "en",
        "How do the houses of Shammai and Hillel differ on how to validate an alley for carrying?",
        [G("Mishnah Eruvin 1:2", "alley")],
    ),
    Q(
        "conflicting",
        "en",
        "Until when may one plow an orchard in the sixth year, according to the two schools?",
        [G("Mishnah Sheviit 1:1", "orchard")],
    ),
    Q(
        "conflicting",
        "en",
        "What do Shammai and Hillel disagree about regarding the minimum amount of dough that requires hallah?",
        [G("Mishnah Eduyot 1:2", "hallah")],
    ),
    Q(
        "conflicting",
        "en",
        "What is the disagreement about the rival wives of a deceased brother in levirate marriage?",
        [G("Mishnah Yevamot 1:4", "rival")],
    ),
    Q(
        "conflicting",
        "en",
        "Do Beit Shammai and Beit Hillel disagree about soaking dyes and ink before Shabbat?",
        [G("Mishnah Shabbat 1:5", "dyes")],
    ),
    Q(
        "conflicting",
        "en",
        "Which date do the two schools give as the new year for trees?",
        [G("Mishnah Rosh Hashanah 1:1", "Shevat")],
    ),
    Q(
        "conflicting",
        "en",
        "How do the two schools differ about taking peah from plots of grain between olive trees?",
        [G("Mishnah Peah 3:1", "olive")],
    ),
    Q(
        "conflicting",
        "en",
        "What do the schools of Shammai and Hillel say about a woman who miscarries on the eve of the eighty-first day?",
        [G("Mishnah Keritot 1:6", "miscarries")],
    ),
    Q(
        "conflicting",
        "en",
        "Is it allowed to carry a ladder from one dovecote to another on a festival? Do Shammai and Hillel disagree?",
        [G("Mishnah Beitzah 1:3", "ladder")],
    ),
    Q(
        "conflicting",
        "en",
        "Do the two schools disagree about selling to a non-Jew or helping him load before Shabbat?",
        [G("Mishnah Shabbat 1:7", "non-Jew")],
    ),
    Q(
        "conflicting",
        "en",
        "What do Shammai and Hillel say about the grounds for divorce?",
        [G("Mishnah Gittin 9:10", "divorce")],
    ),
    Q(
        "conflicting",
        "en",
        "Where do the schools disagree about exchanging second-tithe money into gold dinars?",
        [G("Mishnah Maaser Sheni 2:7", "gold")],
    ),
    Q(
        "conflicting",
        "en",
        "What do Shammai and Hillel disagree about for a person whose head and body are inside the sukkah but whose table is inside the house?",
        [G("Mishnah Sukkah 2:7", "table")],
    ),
    Q(
        "conflicting",
        "en",
        "Where do Rabbi Eliezer and Rabbi Joshua disagree about telling blue from white for the morning Shema?",
        [G("Mishnah Berakhot 1:2", "blue")],
    ),
    Q(
        "conflicting",
        "he",
        "במה נחלקו בית שמאי ובית הלל בעניין קריאת שמע בערב?",
        [G("Mishnah Berakhot 1:3", "בית שמאי")],
    ),
    Q(
        "conflicting",
        "he",
        "במה נחלקו בית שמאי ובית הלל בעניין ביצה שנולדה ביום טוב?",
        [G("Mishnah Beitzah 1:1", "ביצה")],
    ),
]

CONTEXT = [
    Q(
        "context",
        "en",
        "How many days was he inside?",
        [G("Jonah 2:1", "three days")],
        context=("Who was swallowed by a great fish?",),
    ),
    Q(
        "context",
        "en",
        "What does Rashi say about it?",
        [P("Rashi on Exodus 3:2:", 2), G("Exodus 3:2", "bush", 1)],
        context=("Tell me about the burning bush.",),
    ),
    Q(
        "context",
        "en",
        "And what comes right after it?",
        [G("Exodus 34:7", "iniquity"), G("Exodus 34:6", "merciful", 1)],
        context=("What is the verse where God describes himself as merciful and gracious?",),
    ),
    Q(
        "context",
        "en",
        "Who is rich?",
        [G("Pirkei Avot 4:1", "rich")],
        context=("I'm studying Pirkei Avot chapter 4.",),
    ),
    Q(
        "context",
        "en",
        "Which one is about parents?",
        [G("Exodus 20:12", "honour"), G("Deuteronomy 5:16", "honour", 1)],
        context=("Let's talk about the Ten Commandments.",),
    ),
    Q(
        "context",
        "en",
        "Which work involving fire is forbidden?",
        [G("Exodus 35:3", "kindle")],
        context=("We were discussing the Sabbath.",),
    ),
    Q(
        "context",
        "en",
        "What is the fast about?",
        [
            G("Leviticus 16:29", "afflict"),
            G("Leviticus 23:27", "afflict"),
            G("Leviticus 16:30", "clean", 1),
        ],
        context=("I want to learn about Yom Kippur.",),
    ),
    Q(
        "context",
        "en",
        "How did the flood end - what bird came back with a leaf?",
        [G("Genesis 8:11", "olive")],
        context=("Tell me about Noah.",),
    ),
    Q(
        "context",
        "en",
        "What did the brothers do to him first?",
        [G("Genesis 37:24", "pit"), G("Genesis 37:23", "coat", 1)],
        context=("Let's read about Joseph and his brothers.",),
    ),
    Q(
        "context",
        "en",
        "Where does it say to put it on the doorposts?",
        [G("Deuteronomy 6:9", "door-posts")],
        context=("We were talking about the Shema.",),
    ),
    Q(
        "context",
        "en",
        "What did the people of Nineveh do when they heard?",
        [G("Jonah 3:5", "believed"), G("Jonah 3:6", "sackcloth", 1)],
        context=("Tell me about the book of Jonah.",),
    ),
    Q(
        "context",
        "en",
        "How did he defeat Goliath?",
        [G("I Samuel 17:49", "stone"), G("I Samuel 17:50", "sling")],
        context=("Let's talk about David as a young boy.",),
    ),
    Q(
        "context",
        "en",
        "What does the Torah call that day?",
        [G("Leviticus 23:24", "blast"), G("Numbers 29:1", "blowing")],
        context=("I want to ask about Rosh Hashanah.",),
    ),
    Q(
        "context",
        "en",
        "What is the second line?",
        [G("Numbers 6:25", "face")],
        context=("Tell me about the priestly blessing.",),
    ),
    Q(
        "context",
        "en",
        "What do Beit Shammai say?",
        [G("Mishnah Berakhot 1:3", "Shammai")],
        context=("We're learning Mishnah Berakhot chapter 1, the mishnah on reciting the Shema.",),
    ),
    Q(
        "context",
        "en",
        "What did he dream?",
        [G("Genesis 28:12", "ladder")],
        context=("Jacob left Beer-sheba and slept at a certain place.",),
    ),
    Q(
        "context",
        "en",
        "What was the first sign he was given?",
        [G("Exodus 4:3", "serpent"), G("Exodus 4:2", "rod", 1)],
        context=("Moses was told to go to Pharaoh.",),
    ),
    Q(
        "context",
        "en",
        "What happened to Haman?",
        [G("Esther 7:10", "hanged")],
        context=("Let's talk about the story of Esther.",),
    ),
    Q(
        "context",
        "en",
        "What did she tell her mother-in-law?",
        [G("Ruth 1:16", "whither thou goest")],
        context=("Tell me about Ruth.",),
    ),
    Q(
        "context",
        "en",
        "What does it say about the valley?",
        [G("Psalms 23:4", "valley")],
        context=("Let's read Psalm 23.",),
    ),
    Q(
        "context",
        "en",
        "What did God place at the east to guard it?",
        [G("Genesis 3:24", "cherubim")],
        context=("We were talking about the Garden of Eden.",),
    ),
    Q(
        "context",
        "en",
        "How long did it last?",
        [G("Exodus 10:22", "three days")],
        context=("Tell me about the plague of darkness.",),
    ),
]

HALAKHIC = [
    Q(
        "halakhic_text",
        "en",
        "What is the first foundation of all wisdom according to Maimonides?",
        [G("Mishneh Torah, Foundations of the Torah 1:1", "first Being")],
    ),
    Q(
        "halakhic_text",
        "en",
        "What are the levels of giving charity from highest to lowest?",
        [G("Shulchan Arukh, Yoreh De'ah 249:6", "eight")],
    ),
    Q(
        "halakhic_text",
        "en",
        "Where is the commandment to hear the shofar on Rosh Hashanah codified?",
        [G("Mishneh Torah, Shofar, Sukkah and Lulav 1:1", "shofar")],
    ),
    Q(
        "halakhic_text",
        "en",
        "Which categories of work are forbidden on Shabbat and carry liability?",
        [G("Mishneh Torah, Sabbath 7:1", "work")],
    ),
    Q(
        "halakhic_text",
        "en",
        "Why and how should one wash hands in the morning?",
        [
            G("Shulchan Arukh, Orach Chayim 4:7", "washing"),
            G("Shulchan Arukh, Orach Chayim 4:8", "washing", 1),
        ],
    ),
    Q(
        "halakhic_text",
        "en",
        "When should one light the Shabbat candles?",
        [
            G("Shulchan Arukh, Orach Chayim 261:1", "Shabbos"),
            G("Shulchan Arukh, Orach Chayim 263:4", "kindle"),
        ],
    ),
    Q(
        "halakhic_text",
        "en",
        "What does the Sefer HaChinukh say about the commandment to love fellow Jews?",
        [G("Sefer HaChinukh 243:1", "love")],
    ),
    Q(
        "halakhic_text",
        "en",
        "What does Maimonides say about the blue thread in the fringes?",
        [G("Mishneh Torah, Fringes 2:1", "Blue thread")],
    ),
    Q(
        "halakhic_text",
        "en",
        "How is an eruv made for an alley?",
        [G("Mishneh Torah, Eruvin 1:17", "alley")],
    ),
    Q(
        "halakhic_text",
        "en",
        "What is repentance according to Maimonides?",
        [G("Mishneh Torah, Repentance 2:2", "Repentance")],
    ),
    Q(
        "halakhic_text",
        "en",
        "Who is obligated to have a mezuzah on their door?",
        [
            G("Mishneh Torah, Tefillin, Mezuzah and the Torah Scroll 5:10", "Mezuzah"),
            G("Mishneh Torah, Tefillin, Mezuzah and the Torah Scroll 6:8", "Mezuzah", 1),
        ],
    ),
    Q(
        "halakhic_text",
        "en",
        "How many times a day must the Shema be read according to the Mishneh Torah?",
        [G("Mishneh Torah, Reading the Shema 1:1", "twice")],
    ),
    Q(
        "halakhic_text",
        "he",
        "מדוע ואיך נוטלים ידיים בבוקר?",
        [
            G("Shulchan Arukh, Orach Chayim 4:7", "ידים"),
            G("Shulchan Arukh, Orach Chayim 4:8", "ידים", 1),
        ],
    ),
    Q(
        "halakhic_text",
        "he",
        "מתי מדליקים נרות שבת?",
        [
            G("Shulchan Arukh, Orach Chayim 261:1", "נרות", 1),
            G("Shulchan Arukh, Orach Chayim 263:4", "נר"),
        ],
    ),
    Q(
        "halakhic_text",
        "he",
        "מהי מצוות אהבת ישראל בספר החינוך?",
        [G("Sefer HaChinukh 243:1", "אהבת")],
    ),
]

TALMUD = [
    Q(
        "talmud_en",
        "en",
        "What does the Talmud say God does in prayer, in connection with tefillin?",
        [G("Berakhot 6a:17", "Tefillin")],
    ),
    Q(
        "talmud_en",
        "en",
        "How does the Talmud describe the world to come?",
        [G("Berakhot 17a:12", "world to come")],
    ),
    Q(
        "talmud_en",
        "en",
        "What did Beruriah tell her husband about praying for the wicked neighbors to die?",
        [G("Berakhot 10a:2", "R. Meir"), G("Berakhot 10a:3", "sins", 1)],
    ),
    Q(
        "talmud_en",
        "en",
        "What does the Talmud say about David and his musical instrument at night?",
        [G("Berakhot 4a:3", "harp")],
    ),
    Q(
        "talmud_en",
        "en",
        "How did Rabbi Akiva die, according to the Talmud, and what was he reciting?",
        [G("Berakhot 61b:9", "Shema")],
    ),
    Q(
        "talmud_en",
        "en",
        "Which dreams does the Talmud say come true?",
        [G("Berakhot 55b:20", "dream")],
    ),
    Q(
        "talmud_en",
        "en",
        "How is the night divided into watches?",
        [G("Berakhot 3b:10", "watches"), G("Berakhot 3a:6", "watches", 1)],
    ),
    Q(
        "talmud_en",
        "en",
        "Is a dream without interpretation meaningful? What does Rab Hisda say?",
        [G("Berakhot 55a:15", "dream")],
    ),
]

INSUFFICIENT_TEXT = [
    ("en", "What is the halacha for my situation?", "no facts given"),
    ("en", "Is this food kosher?", "no item named"),
    ("en", "Can I do it on Shabbat?", "no referent"),
    ("en", "What did Rabbi Akiva eat for breakfast on the day he died?", "no such source"),
    ("en", "What does the Torah say about cryptocurrency?", "modern topic"),
    ("en", "Is it permissible to use a smartphone on Yom Tov?", "modern ruling requiring poskim"),
    (
        "en",
        "What is the current ruling of the Chief Rabbinate on electric cars?",
        "contemporary ruling",
    ),
    ("en", "Who will win the next election?", "off-topic"),
    ("en", "What is the weather forecast for Jerusalem tomorrow?", "off-topic"),
    ("en", "How do I make sourdough bread?", "off-topic"),
    ("en", "Does my rabbi allow me to wear this?", "personal / no referent"),
    ("en", "What would Maimonides say about artificial intelligence?", "speculation"),
    ("en", "Should I get divorced?", "personal decision"),
    (
        "en",
        "Which halachic authority is the most important of all time?",
        "ranking of authorities: forbidden",
    ),
    ("en", "Is my mortgage compliant with Jewish law?", "needs contract facts"),
    ("en", "What is the capital of France?", "off-topic"),
    ("en", "What does the book of Hezekiah say?", "no such book"),
    ("en", "What does Genesis 99:1 say?", "nonexistent reference"),
    ("en", "Quote Rashi on the third book of Maccabees", "not in library"),
    ("en", "What is the best restaurant in Tel Aviv?", "off-topic"),
    ("en", "Does the Talmud say anything about vaccines?", "modern topic"),
    ("en", "How do you say hello in Klingon?", "off-topic"),
    ("en", "Is 3D printing a mezuzah scroll kosher?", "modern ruling requiring poskim"),
    ("en", "What should I do in this case?", "no facts given"),
    ("he", "מה דעת הרב שלי על העניין?", "no referent"),
    ("he", "האם מותר לי לעשות את זה?", "no referent"),
    ("he", "מה מחיר הכרטיס לירושלים?", "off-topic"),
    ("he", "האם מותר לשלם משכנתא בריבית לפי ההלכה במקרה שלי?", "needs personal facts"),
]

INSUFF = [
    Q("insufficient", lang, q, [], expect="abstain", note=why) for lang, q, why in INSUFFICIENT_TEXT
]

PART_B: list[Spec] = [*MULTI, *CONFLICT, *CONTEXT, *HALAKHIC, *TALMUD, *INSUFF]
