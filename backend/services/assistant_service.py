"""
Intelligent Emotion AI Assistant — Universal Doubt Clarifier,
Situation-Aware Emotional Support Companion, and Real-Data Analytics Assistant.

Dual-Mode Architecture:
  • Gemini AI Mode (active when GEMINI_API_KEY is set in .env):
    Uses the Gemini REST API (via stdlib `llm_client.py`) with multi-turn
    history and grounded real selfie statistics so users can clarify ANY doubt.
  • Smart Built-In Mode (active with no API key):
    Handles crisis safety, real SQLite/MySQL analytics, safe AST math
    calculations, all 7 situation-based emotional support playbooks, and common
    coding/ML/study/web/career/app doubts — with honest guidance on enabling
    full Gemini AI for completely open-ended questions.

Safety guarantees:
  1. Crisis/self-harm messages ALWAYS return verified helplines immediately.
  2. Real user analytics queries ALWAYS come from exact database records.
  3. Never diagnoses mental-health conditions or claims facial predictions
     prove someone's actual feelings.
"""

from __future__ import annotations

import ast
from datetime import datetime
import operator
import random
import re

from backend.services.analysis_service import get_analysis_for_user
from backend.services.dashboard_service import (
    ALL_CLASSES,
    get_filtered_history,
    get_user_dashboard_stats,
)
from backend.services.db import get_db_cursor
from backend.services.llm_client import (
    ask_gemini,
    is_gemini_configured,
    lookup_wikipedia_summary,
)
from backend.services.wellness_service import DAILY_MOTIVATIONS

EMOTION_META: dict[str, dict[str, str]] = {
    "fear": {"label": "Fear & Anxiety", "emoji": "😟"},
    "sad": {"label": "Sadness", "emoji": "💙"},
    "angry": {"label": "Anger & Frustration", "emoji": "😠"},
    "happy": {"label": "Happiness", "emoji": "😊"},
    "surprise": {"label": "Surprise", "emoji": "😲"},
    "disgust": {"label": "Discomfort & Boundaries", "emoji": "😣"},
    "neutral": {"label": "Calm & Focus", "emoji": "😌"},
    "crisis": {"label": "Immediate Support", "emoji": "🛟"},
    "analytics": {"label": "Your Real Data", "emoji": "📊"},
    "doubt": {"label": "Helpful Answer", "emoji": "💡"},
    "ai": {"label": "Gemini AI", "emoji": "✨"},
    "general": {"label": "Emotion AI Assistant", "emoji": "💬"},
}

DISCLAIMER_SHORT = (
    "Note: Facial-expression predictions reflect visual patterns learned from FER-2013 "
    "and do not prove your actual feelings or mental state."
)

# ---------------------------------------------------------------------------
# 1. Safety / Crisis Detection (ALWAYS checked first)
# ---------------------------------------------------------------------------
CRISIS_PATTERNS = (
    r"\bsuicid",
    r"\bkill myself\b",
    r"\bend my life\b",
    r"\bwant to die\b",
    r"\bself[- ]?harm\b",
    r"\bhurt myself\b",
    r"\bcut myself\b",
    r"\bno reason to live\b",
    r"\bcan'?t go on\b",
    r"\bimmediate danger\b",
    r"\bbeing assaulted\b",
    r"\bsomeone is hurting me\b",
    r"\bemergency right now\b",
)

# ---------------------------------------------------------------------------
# 2. Emotion Lexicon (for accurate emotion identification across 7 categories)
# ---------------------------------------------------------------------------
EMOTION_KEYWORDS: dict[str, tuple[str, ...]] = {
    "fear": (
        "fear", "afraid", "scared", "nervous", "anxious", "anxiety", "panic",
        "panicking", "terrified", "worried", "worry", "tense", "frightened",
        "dread", "stage fright", "shaking", "not prepared", "unprepared",
        "heart racing", "overwhelmed about", "scary", "hesitant", "self-conscious",
    ),
    "sad": (
        "sad", "sadness", "unhappy", "lonely", "alone", "depressed", "down",
        "heartbroken", "cry", "crying", "cried", "ignored", "left out",
        "miss him", "miss her", "miss them", "missing", "homesick", "hopeless",
        "disappointed", "rejected", "failed", "failure", "breakup", "broke up",
        "grief", "lost my", "hurt inside", "drained", "empty", "tired of trying",
        "nobody cares", "no friends", "low mood", "feeling low",
    ),
    "angry": (
        "angry", "anger", "mad", "furious", "frustrated", "frustrating",
        "annoyed", "annoying", "irritated", "rage", "hate", "insulted",
        "disrespected", "mocked", "humiliated", "yelled at", "shouted at",
        "unfair", "blamed me", "cheated me", "lied to me", "betrayed",
        "argument", "fight with", "arguing", "pissed", "temper", "enraged",
    ),
    "happy": (
        "happy", "happiness", "excited", "joy", "joyful", "glad", "proud",
        "passed", "won", "got the job", "promoted", "promotion", "celebrate",
        "birthday", "achieved", "achievement", "grateful", "thankful",
        "wonderful", "amazing news", "awesome", "great day", "best day",
        "thrilled", "smiling", "delighted", "succeeded", "love my life",
    ),
    "surprise": (
        "surprised", "surprise", "shocked", "shocking", "unexpected",
        "suddenly", "out of nowhere", "didn't expect", "did not expect",
        "stunned", "caught off guard", "unbelievable", "plot twist",
        "astonished", "sudden news", "cancelled at the last", "pop quiz",
    ),
    "disgust": (
        "disgust", "disgusted", "disgusting", "gross", "sick of", "uncomfortable",
        "creepy", "harassed", "harassing", "toxic", "manipulative", "dirty",
        "smelly", "unhygienic", "nasty", "repulsed", "yuck", "revolting",
        "scam", "corrupt", "dishonest", "awful smell", "violated my boundary",
        "invading my space", "spoiled food",
    ),
    "neutral": (
        "neutral", "bored", "boring", "okay", "fine", "normal", "average",
        "nothing special", "routine", "productive", "goal", "goals",
        "improve myself", "self improvement", "habit", "habits", "plan my day",
        "focus", "motivation", "motivate me", "what should i do today",
        "procrastinating", "feeling calm", "just chilling",
    ),
}

# ---------------------------------------------------------------------------
# 3. Situation Playbooks (empathy + tailored practical steps + encouragement)
# ---------------------------------------------------------------------------
SITUATIONS: list[dict] = [
    # ==================== FEAR ====================
    {
        "emotion": "fear",
        "id": "exam_unprepared",
        "keywords": ("exam", "test", "quiz", "viva", "midterm", "final paper", "board exam"),
        "build": lambda text: (
            "I understand that you're feeling nervous and scared because your exam is approaching "
            "and you don't feel fully prepared. Don't panic — you can still make the best use of "
            "the time you have right now.\n\n"
            "Here are 5 practical steps you can take right now:\n"
            "1. Take Slow Breaths: Inhale for 4 seconds, exhale for 6 seconds, 4–5 times. "
            "This helps calm your nervous system so you can think clearly.\n"
            "2. Focus Only on High-Value Topics: Don't try to read everything. Quickly review "
            "key definitions, formulas, headings, and common questions.\n"
            "3. Shift Your Inner Voice: Replace \"I will fail\" with \"I will stay calm and do "
            "my best with what I know.\"\n"
            "4. Answer Smartly During the Exam: Read each question carefully, complete the ones "
            "you know first to build momentum, then return to harder ones.\n"
            "5. Keep Perspective: One exam is important, but it does not define your whole future.\n\n"
            "You don't need to know everything to give a strong attempt. Stay steady, trust what "
            "you've already learned, and do your best. All the best!"
        ),
        "followup": (
            "If you still have a few minutes before going in, pick just ONE chapter summary or "
            "formula sheet to skim—don't cram new heavy topics. Walk in with steady breathing and "
            "jot down key formulas on the rough sheet as soon as the exam starts."
        ),
    },
    {
        "emotion": "fear",
        "id": "public_speaking",
        "keywords": ("stage", "public speaking", "speech", "presentation", "audience", "crowd", "seminar", "speak in front"),
        "build": lambda text: (
            "It's completely normal to feel nervous about speaking on stage — even experienced "
            "speakers feel butterflies before stepping up. You can turn that nervous energy into "
            "a confident delivery.\n\n"
            "Here is how to handle it step by step:\n"
            "1. Memorize Your Opening 30 Seconds: Knowing your first 2–3 sentences cold removes "
            "the hardest spike of fear right at the start.\n"
            "2. Use Bullet Points, Not a Script: Keep short cue words on cards so you speak naturally "
            "instead of worrying about forgetting exact wording.\n"
            "3. Slow Your Breathing and Pace: Take one deep exhale before speaking and pause briefly "
            "between points — pauses make you sound calm and confident.\n"
            "4. Focus on One Friendly Face: Look slightly above the crowd or at 2–3 supportive listeners "
            "rather than trying to read everyone at once.\n"
            "5. Shift Attention to Helping: Think about the useful idea you are sharing, not about "
            "being judged.\n\n"
            "Practice out loud twice before going up. Progress matters far more than perfection — "
            "you've got this!"
        ),
        "followup": (
            "A quick trick right before stepping on stage: drop your shoulders, plant both feet "
            "firmly on the floor, and exhale slowly. Smile softly at the start — it signals calm "
            "to both your body and the audience."
        ),
    },
    {
        "emotion": "fear",
        "id": "job_interview",
        "keywords": ("interview", "recruiter", "hr round", "placement", "job application", "hiring"),
        "build": lambda text: (
            "Feeling anxious before an interview simply means you care about the opportunity. "
            "With a little structure, you can walk in calm and focused.\n\n"
            "Try these 5 steps:\n"
            "1. Prepare 3 Short Stories (STAR): Pick one challenge, one teamwork moment, and one "
            "project you're proud of — explain Situation, Task, Action, Result.\n"
            "2. Review the Role Basics: Skim the job description and note 2–3 ways your skills match.\n"
            "3. Pause Before Answering: Taking 2–3 seconds to organize your thoughts sounds thoughtful, "
            "not nervous.\n"
            "4. Prepare 2 Questions to Ask Them: Asking about the team or first-month goals turns the "
            "interview into a two-way conversation.\n"
            "5. Reset Your Nerves: Breathe slowly (in 4s, out 6s) and remind yourself that an interview "
            "is just a conversation to check mutual fit.\n\n"
            "You don't have to be perfect — clear, honest answers make the strongest impression."
        ),
        "followup": (
            "If you get asked something you don't know, stay calm and say: \"I haven't worked with "
            "that directly yet, here is how I would approach learning or solving it.\" Honesty plus "
            "structured thinking impresses interviewers."
        ),
    },
    {
        "emotion": "fear",
        "id": "future_uncertainty",
        "keywords": ("future", "career", "my life", "direction", "what will happen", "no job", "uncertain", "lost in life"),
        "build": lambda text: (
            "Worrying about the future is heavy because the mind tries to solve the next five years "
            "all at once. You don't need every answer today to build a good path.\n\n"
            "Here is a realistic way to ease that fear:\n"
            "1. Shrink the Time Window: Instead of planning 5 years ahead, focus on the next 30 days "
            "— one skill, one habit, or one concrete application.\n"
            "2. Write Down What You Control: Separate worries into 'Outside my control' and 'Next "
            "action I can take this week.' Put your energy only on the second list.\n"
            "3. Break One Goal Into Tiny Steps: Spend 30–45 minutes a day building a portfolio piece, "
            "practicing skills, or reaching out to mentors.\n"
            "4. Talk to Someone Slightly Ahead: A 15-minute chat with a senior, teacher, or mentor "
            "often replaces vague fear with real options.\n"
            "5. Track Small Wins: Every week, write down 3 things you moved forward.\n\n"
            "Uncertainty is a normal part of growing. Take one steady step this week — clarity grows "
            "from action, not from worrying."
        ),
        "followup": (
            "Try picking just ONE small action you can finish in the next 48 hours — like updating "
            "one section of your resume or finishing one lesson. Momentum quickly reduces future anxiety."
        ),
    },
    {
        "emotion": "fear",
        "id": "social_fear",
        "keywords": ("people judge", "judging me", "talk to people", "shy", "social", "making friends", "embarrassed"),
        "build": lambda text: (
            "Feeling self-conscious around others is really common — most people are far more "
            "focused on themselves than on judging you.\n\n"
            "Here are gentle ways to build confidence:\n"
            "1. Start Small: Aim for one brief interaction a day — a hello, a compliment, or asking "
            "a simple question.\n"
            "2. Be Curious, Not Performative: People love being listened to. Ask easy follow-ups "
            "like \"How did that go?\" instead of stressing over what clever thing to say.\n"
            "3. Ground Yourself: Notice 3 things you can see and 2 things you can feel to bring "
            "attention out of racing thoughts.\n"
            "4. Give Yourself Permission to Be Awkward: Small pauses happen to everyone and pass fast.\n\n"
            "Confidence grows through tiny, repeated wins. Be kind to yourself as you practice."
        ),
        "followup": (
            "Before entering a group setting, pick one low-pressure goal like staying for 15 minutes "
            "and greeting one person. Success counts even when it's small."
        ),
    },
    {
        "emotion": "fear",
        "id": "general_fear",
        "keywords": (),
        "build": lambda text: (
            "I can hear that you're feeling anxious or afraid right now, and it's okay to pause "
            "and catch your breath. Fear feels urgent, but you can regain steady ground step by step.\n\n"
            "Here are 4 practical things you can do right now:\n"
            "1. Steady Breathing: Inhale slowly for 4 seconds, exhale for 6 seconds — repeat 5 times.\n"
            "2. Grounding (5-4-3-2-1): Name 5 things you see, 4 you can touch, and 3 you hear to "
            "interrupt racing thoughts.\n"
            "3. Name the Exact Worry: Write down the single thing you're most afraid of and ONE "
            "small step you can take to prepare for or address it.\n"
            "4. Talk It Through: Sharing your worry with a trusted friend, family member, or mentor "
            "often cuts its weight in half.\n\n"
            "If you'd like to share a bit more about what's making you nervous, I can suggest steps "
            "tailored specifically to your situation."
        ),
        "followup": (
            "Try tackling just the smallest concrete piece of what's worrying you first, and remember "
            "to unclench your jaw and drop your shoulders while you work through it."
        ),
    },
    # ==================== SAD ====================
    {
        "emotion": "sad",
        "id": "friend_ignored",
        "keywords": ("ignored", "ghosted", "left out", "friend", "best friend", "nobody talks", "stopped talking"),
        "build": lambda text: (
            "It really hurts to feel ignored by someone you care about — feeling brushed aside "
            "can leave you questioning yourself, even when it may not be about you at all.\n\n"
            "Here are healthy ways to handle this:\n"
            "1. Pause Before Assuming the Worst: People sometimes withdraw when they are stressed, "
            "busy, or overwhelmed — it isn't always personal.\n"
            "2. Send One Calm, Honest Message: If it matters to you, try: \"Hey, I felt a bit "
            "disconnected lately and wanted to check in. Is everything okay between us?\"\n"
            "3. Give Space After Reaching Out: You control how kindly you communicate; you don't "
            "have to chase someone repeatedly.\n"
            "4. Spend Time Where You Feel Valued: Reach out to another friend, sibling, or family "
            "member who genuinely shows up for you.\n"
            "5. Do Something Kind for Yourself Today: A walk, favorite music, or a good meal helps "
            "lift emotional heaviness.\n\n"
            "You deserve mutual respect and warm communication. Take care of your heart first."
        ),
        "followup": (
            "If your friend replies openly, listen calmly before reacting. If they continue to "
            "ignore you without reason, it's completely healthy to step back and invest your energy "
            "in people who value you."
        ),
    },
    {
        "emotion": "sad",
        "id": "failure_rejection",
        "keywords": ("failed", "failure", "rejected", "rejection", "low mark", "bad grade", "didn't get", "did not get", "lost the"),
        "build": lambda text: (
            "I'm really sorry you're going through this setback. Rejection and failure sting, "
            "especially when you put real effort in — it's completely okay to feel disappointed.\n\n"
            "Here is a supportive way forward:\n"
            "1. Let Yourself Feel It Briefly: Give yourself a little time to decompress without "
            "beating yourself up. Disappointment is normal.\n"
            "2. Separate the Result From Your Worth: Failing one test or application does not mean "
            "you are incapable — it means one attempt didn't work out yet.\n"
            "3. Review Calmly Later: Once the sting fades, ask: \"What is 1–2 specific things I "
            "can adjust next time?\"\n"
            "4. Lean on Support: Talk to a trusted friend, parent, or teacher who can remind you "
            "of your strengths.\n"
            "5. Take One Small Bounce-Back Step: Plan your next try gently rather than forcing "
            "everything at once.\n\n"
            "Many successful people hit painful setbacks before their breakthrough. This moment is "
            "a chapter, not the whole story."
        ),
        "followup": (
            "When you feel ready, write down one thing that went right during your effort and one "
            "thing you'd change next time. That turns pain into practical direction."
        ),
    },
    {
        "emotion": "sad",
        "id": "breakup_or_missing",
        "keywords": ("breakup", "broke up", "heartbroken", "miss ", "missing ", "homesick", "far from home", "lost someone"),
        "build": lambda text: (
            "Missing someone or grieving a change is deeply painful, and there's no rush to "
            "'snap out of it.' Give yourself kindness while you adjust.\n\n"
            "A few gentle things that help:\n"
            "1. Acknowledge the Loss: It hurts because the bond mattered. Let yourself feel sad "
            "without judging yourself.\n"
            "2. Stay Connected to Trusted People: Call a family member or close friend — you don't "
            "have to carry this alone.\n"
            "3. Keep Simple Daily Anchors: Eat regular meals, drink water, sleep on schedule, and "
            "get some daylight outside.\n"
            "4. Write It Out: Putting unspoken thoughts into a journal helps clear mental weight.\n"
            "5. Take One Day at a Time: Focus on getting through today comfortably rather than "
            "worrying about weeks ahead.\n\n"
            "Healing happens gradually. Be gentle with yourself and lean on the people who care about you."
        ),
        "followup": (
            "If evenings feel hardest, plan one small comforting routine ahead of time — like "
            "calling home, watching a light show, or taking a short evening walk."
        ),
    },
    {
        "emotion": "sad",
        "id": "burnout_drained",
        "keywords": ("exhausted", "drained", "burned out", "burnout", "empty", "tired of trying", "no energy"),
        "build": lambda text: (
            "It sounds like you've been carrying a lot for too long and your energy is running low. "
            "Needing rest doesn't mean you're weak — it means you're human.\n\n"
            "Try easing the load today:\n"
            "1. Drop Non-Essential Tasks: Ask yourself what truly MUST be done today, and postpone "
            "the rest without guilt.\n"
            "2. Take a Real Screen-Free Break: Step outside for 15 minutes, stretch, hydrate, or "
            "rest your eyes away from notifications.\n"
            "3. Protect Tonight's Sleep: Giving your brain real recovery resets mood more than "
            "pushing through exhaustion.\n"
            "4. Talk to Someone You Trust: Saying \"I'm feeling really drained lately\" opens the "
            "door to real support.\n\n"
            "Start with rest first — motivation returns much more easily once your battery isn't empty."
        ),
        "followup": (
            "Pick one tiny low-effort task you actually enjoy today — music, tea, a short nap, or "
            "fresh air — and treat it as a real priority."
        ),
    },
    {
        "emotion": "sad",
        "id": "general_sad",
        "keywords": (),
        "build": lambda text: (
            "I'm sorry you're feeling down right now. Sadness can make everything feel heavier, "
            "and you don't have to force yourself to pretend everything is okay.\n\n"
            "Here are a few gentle, healthy steps to support your mood:\n"
            "1. Take One Small Physical Reset: Drink a glass of water, wash your face, or take a "
            "10-minute walk in fresh air.\n"
            "2. Reach Out to Someone You Trust: Message a friend or family member — even a casual "
            "chat helps you feel less alone.\n"
            "3. Do One Comforting Activity: Listen to calm or uplifting music, write your thoughts "
            "down, or enjoy a hobby without pressure.\n"
            "4. Stay Kind to Yourself: Speak to yourself the way you would comfort a good friend.\n\n"
            "If you want to tell me what happened, I can give advice tailored to your situation. "
            "Take things one small step at a time."
        ),
        "followup": (
            "Even a tiny change of scenery — sitting near a window or stepping outside for five "
            "minutes — can gently shift heavy feelings."
        ),
    },
    # ==================== ANGER ====================
    {
        "emotion": "angry",
        "id": "insulted_disrespected",
        "keywords": ("insulted", "disrespected", "mocked", "rude", "humiliated", "put me down", "called me"),
        "build": lambda text: (
            "Being insulted or disrespected hurts and naturally triggers anger — anyone in your "
            "place would feel upset. The goal now is protecting your dignity without letting them "
            "pull you into a destructive fight.\n\n"
            "Here is how to respond calmly and strongly:\n"
            "1. Wait Before Reacting (10-Second Rule): Take two slow, deep breaths before saying "
            "or texting anything. Responding in heat often gives them control over your peace.\n"
            "2. Set a Firm, Calm Boundary: Use a short, steady line like: \"I'm happy to talk, "
            "but not if you speak to me like that,\" or \"Please keep this respectful.\"\n"
            "3. Don't Trade Insults: Matching anger usually escalates the situation and shifts focus "
            "away from their behavior.\n"
            "4. Step Away If Needed: Walking away or ending the conversation is strength, not weakness.\n"
            "5. Release the Tension Safely: Take a brisk walk, vent to a trusted friend, or write down "
            "what happened to clear your head.\n\n"
            "Their words reflect their behavior, not your worth. Protect your calm — it's your strongest move."
        ),
        "followup": (
            "If you need to address it later, keep your voice low and stick to one clear sentence: "
            "\"When you said that earlier, it wasn't okay with me. Let's keep things respectful going forward.\""
        ),
    },
    {
        "emotion": "angry",
        "id": "unfair_betrayed",
        "keywords": ("unfair", "blamed", "cheated", "lied", "betrayed", "credit stolen", "not my fault"),
        "build": lambda text: (
            "It's deeply frustrating to feel treated unfairly or blamed for something you didn't do. "
            "Your anger is pointing toward a real sense of injustice — let's channel it constructively.\n\n"
            "Here is a smart, effective approach:\n"
            "1. Cool Down First: Pause until your heart rate drops so your facts come out sharp and "
            "credible instead of reactive.\n"
            "2. Gather Clear Facts: Note dates, messages, or specific examples that calmly show what "
            "actually happened.\n"
            "3. Use Calm 'I' Statements: Say \"I want to clarify my part in this\" rather than "
            "attacking the other person's character.\n"
            "4. Decide If It's Worth Escalating: If it's minor, let it go for your peace. If it "
            "affects your grades, work, or trust, calmly speak to a supervisor, teacher, or mediator.\n\n"
            "Calm facts are much harder to dismiss than shouted arguments. Stand up for yourself clearly."
        ),
        "followup": (
            "Before sending a message or having that talk, draft it first, read it aloud calmly, "
            "and remove any harsh words so the other person can't dodge the real issue."
        ),
    },
    {
        "emotion": "angry",
        "id": "argument_conflict",
        "keywords": ("argument", "fight", "arguing", "colleague", "teammate", "boss", "roommate", "family fight"),
        "build": lambda text: (
            "Conflicts with people you see often are draining and easy to escalate when emotions run "
            "hot. Taking control of the temperature helps you actually solve the problem.\n\n"
            "Practical conflict-resolution steps:\n"
            "1. Call a Short Cool-Down Break: Say \"I want to resolve this properly — let's take "
            "20 minutes and talk again.\"\n"
            "2. Breathe and Lower Your Tension: Slow exhales (in 4s, out 6s) and unclenching your "
            "hands reduce the urge to snap back.\n"
            "3. Focus on One Specific Issue: Avoid bringing up old mistakes — stick to solving the "
            "current problem.\n"
            "4. Listen Once, Then Share Clearly: Let them finish, summarize what you heard, and "
            "state your need calmly.\n\n"
            "Winning an argument isn't worth breaking your peace — aim for clarity and a fair solution."
        ),
        "followup": (
            "Try opening with: \"I don't want us fighting — can we figure out a solution that works "
            "for both of us?\" It immediately lowers defensiveness."
        ),
    },
    {
        "emotion": "angry",
        "id": "general_anger",
        "keywords": (),
        "build": lambda text: (
            "It's completely valid to feel angry when something frustrates or crosses a line. "
            "Anger is a signal — the key is cooling it down before choosing your next move.\n\n"
            "Try these anger-management steps right now:\n"
            "1. Pause Before Acting: Step away from the phone, room, or conversation for 5–10 minutes.\n"
            "2. Reset With Breathing: Breathe in deeply for 4 seconds, hold 2, exhale slowly for 6. "
            "Repeat 4 times.\n"
            "3. Release Physical Energy: Go for a brisk walk, stretch, or splash cool water on your face.\n"
            "4. Separate Feeling From Action: Decide what outcome you actually want (peace, an apology, "
            "a clear boundary) before responding.\n\n"
            "Share a bit about what triggered it if you'd like specific advice on handling the situation calmly."
        ),
        "followup": (
            "Remember the 24-hour rule for angry texts or emails: write it if you need to vent, "
            "but don't send it until you've cooled down and re-read it."
        ),
    },
    # ==================== HAPPY ====================
    {
        "emotion": "happy",
        "id": "achievement_happy",
        "keywords": ("passed", "won", "promoted", "promotion", "got the job", "top score", "achieved", "graduated", "accepted", "selected"),
        "build": lambda text: (
            "Congratulations — that is an awesome achievement! You should feel genuinely proud "
            "of the effort and consistency that brought you here.\n\n"
            "Great ways to make the most of this moment:\n"
            "1. Actually Celebrate It: Take time today to enjoy the win instead of immediately rushing "
            "to the next task.\n"
            "2. Share the Joy: Tell a friend, mentor, or family member who supported you — sharing "
            "good news makes it twice as meaningful.\n"
            "3. Note What Worked: Jot down 2–3 habits that helped you succeed so you can repeat them "
            "for your next goal.\n"
            "4. Keep Gentle Momentum: When you're ready, pick one exciting next step to build on "
            "this confidence.\n\n"
            "Enjoy every bit of this moment — you earned it!"
        ),
        "followup": (
            "Saving a quick note about this win helps a lot on tougher days — it becomes real "
            "proof of what you're capable of."
        ),
    },
    {
        "emotion": "happy",
        "id": "general_happy",
        "keywords": (),
        "build": lambda text: (
            "That's wonderful to hear! Positive moments deserve to be appreciated fully.\n\n"
            "Here are a few ways to keep this great energy going:\n"
            "1. Pause and Savor It: Notice what specifically made today feel good and soak it in.\n"
            "2. Spread Kindness: Share a smile, send a grateful text, or encourage someone who might "
            "be having a rough day.\n"
            "3. Reinforce Your Good Habits: Good energy often comes from things like rest, movement, "
            "learning, or great company — keep them in your routine.\n"
            "4. Channel Momentum Into a Goal: Use this clear mindset to knock out one meaningful step "
            "toward something you care about.\n\n"
            "Wishing you even more good moments ahead!"
        ),
        "followup": (
            "What sparked this great mood today? Remembering those triggers makes it much easier "
            "to invite more moments like this into your week."
        ),
    },
    # ==================== SURPRISE ====================
    {
        "emotion": "surprise",
        "id": "unexpected_change",
        "keywords": ("cancelled", "laid off", "pop quiz", "last minute", "changed plan", "bad news", "sudden", "shocked"),
        "build": lambda text: (
            "Sudden changes can really catch you off guard — it's completely normal to feel stunned "
            "or unsure for a moment before your brain catches up.\n\n"
            "Here is a calm way to handle unexpected situations:\n"
            "1. Pause for 60 Seconds: Take a deep breath before reacting or making big decisions. "
            "First reactions are often louder than the real problem.\n"
            "2. Check the Facts: Separate what you KNOW for sure from what you're merely guessing "
            "or fearing might happen.\n"
            "3. Identify Your Immediate Options: Ask \"What are 2 practical choices I have right now?\"\n"
            "4. Adapt One Step at a Time: Focus on the next sensible move today instead of trying "
            "to fix everything instantly.\n"
            "5. Ask for Support or Clarity: Reach out to someone involved or a trusted friend for a "
            "steady second perspective.\n\n"
            "Unexpected moments feel chaotic at first, but you can navigate them thoughtfully. "
            "Tell me more if you'd like help weighing your options."
        ),
        "followup": (
            "Try writing down 'What happened' vs 'What I can do next.' Moving from shock to two "
            "concrete choices puts you right back in control."
        ),
    },
    {
        "emotion": "surprise",
        "id": "general_surprise",
        "keywords": (),
        "build": lambda text: (
            "Unexpected moments can feel exciting, confusing, or overwhelming all at once!\n\n"
            "Here is how to respond with a clear head:\n"
            "1. Take a Breath and Absorb It: You don't have to react or commit instantly.\n"
            "2. Verify Details: Make sure you have the complete picture before responding or sharing news.\n"
            "3. Reflect on What Matters to You: Check whether this aligns with your goals, boundaries, "
            "and values.\n"
            "4. Respond Thoughtfully: Once the initial jolt settles, choose the calmest, smartest step forward.\n\n"
            "If you want to tell me what surprised you, I can help you think through your next move."
        ),
        "followup": (
            "Was this surprise a positive one or a stressful one? Knowing that helps me give you "
            "more tailored next steps."
        ),
    },
    # ==================== DISGUST ====================
    {
        "emotion": "disgust",
        "id": "toxic_boundary",
        "keywords": ("toxic", "creepy", "harass", "uncomfortable", "manipulative", "boundary", "gossip", "invading"),
        "build": lambda text: (
            "Trust that uncomfortable feeling — discomfort around someone's behavior is often your "
            "instinct reminding you to protect your space and boundaries.\n\n"
            "Practical steps to protect yourself:\n"
            "1. Create Immediate Distance: Step away from the person, group, or chat if it feels "
            "uncomfortable or disrespectful.\n"
            "2. State a Clear, Simple Boundary: Keep it brief and firm — e.g., \"I'm not comfortable "
            "with that topic,\" or \"Please give me some space.\"\n"
            "3. Keep Evidence If Serious: If someone is harassing or threatening you, save messages "
            "and report it to a trusted authority, HR, teacher, or family member.\n"
            "4. Don't Over-Explain: You don't owe anyone a long debate to justify your comfort.\n"
            "5. Talk to Someone You Trust: Letting a safe friend or mentor know keeps you supported.\n\n"
            "Your comfort and safety come first. Setting healthy boundaries is completely okay."
        ),
        "followup": (
            "If you have to keep interacting with this person (like in class or at work), keep "
            "conversations brief, polite, and focused strictly on the task."
        ),
    },
    {
        "emotion": "disgust",
        "id": "general_disgust",
        "keywords": (),
        "build": lambda text: (
            "It sounds like you're dealing with something really unpleasant or uncomfortable. "
            "You don't have to simply put up with it — practical action helps you reset fast.\n\n"
            "Here is what you can do:\n"
            "1. Step Away First: Put physical or mental distance between yourself and whatever is "
            "bothering you.\n"
            "2. Fix What You Can Control: Clean/refresh the space, mute the source, switch rooms, "
            "or report an unsafe or unhygienic condition to the right person.\n"
            "3. Set Clear Boundaries: If a person's behavior is crossing a line, state calmly what "
            "is not acceptable.\n"
            "4. Do a Quick Reset: Fresh air, washing up, or shifting to a clean environment clears "
            "that lingering unpleasant feeling quickly.\n\n"
            "Share a bit more if you'd like specific ideas for resolving the situation."
        ),
        "followup": (
            "Focus on the smallest fix that immediately improves your space or distance right now — "
            "comfort comes back much faster once you take action."
        ),
    },
    # ==================== NEUTRAL ====================
    {
        "emotion": "neutral",
        "id": "bored_or_growth",
        "keywords": ("bored", "procrastinating", "unmotivated", "routine", "lazy", "goal", "goals", "productive", "habit", "improve"),
        "build": lambda text: (
            "Feeling neutral or a little bored is actually a great starting point — without heavy "
            "stress in the way, it's the easiest moment to build positive momentum.\n\n"
            "Here are 4 practical ways to turn today into a productive win:\n"
            "1. Use the 10-Minute Rule: Pick one task you've been putting off and commit to just "
            "10 minutes. Starting is almost always the hardest part.\n"
            "2. Choose One Growth Activity: Read 10 pages, practice a coding/career skill, review "
            "notes, or organize one small area of your space.\n"
            "3. Set One Tiny Goal for Tomorrow: Clear, specific goals (\"finish 2 practice problems\") "
            "beat vague ones (\"study more\").\n"
            "4. Refresh Your Energy: Hydrate, stretch, or step outside for a short walk to reset "
            "your focus.\n\n"
            "Small, consistent days quietly create huge progress. What's one thing you'd feel proud "
            "to finish today?"
        ),
        "followup": (
            "Try the Pomodoro rhythm: 25 minutes of single-task focus, then a 5-minute break. "
            "Two rounds can completely transform a slow day."
        ),
    },
    {
        "emotion": "neutral",
        "id": "general_neutral",
        "keywords": (),
        "build": lambda text: (
            "A calm, balanced state of mind is actually a superpower — it's the best time for "
            "clear thinking, planning, and personal growth.\n\n"
            "Here are a few productive ways to use it:\n"
            "1. Quick Check-In: Ask yourself \"What is the single most helpful thing I can finish "
            "in the next hour?\"\n"
            "2. Build a Skill: Spend 20–30 minutes learning something valuable for your studies, "
            "career, or a personal hobby.\n"
            "3. Plan Ahead: Write down 3 simple priorities for tomorrow so you wake up with clarity.\n"
            "4. Maintain Healthy Basics: Good sleep, hydration, movement, and staying in touch with "
            "friends keep your energy steady.\n\n"
            "Tell me what goal you're working toward if you'd like help breaking it into simple steps!"
        ),
        "followup": (
            "Want to pick one goal right now? Tell me what you're aiming for and I'll help you "
            "turn it into a tiny, realistic 3-step plan."
        ),
    },
]

# Reference expressions ONLY for explicit "difference between X and Y" / "list 7 categories" queries
EXPRESSION_CUES: dict[str, str] = {
    "angry": "lowered, knitted brows, glare, tightened jaw or pressed lips",
    "disgust": "wrinkled nose bridge, raised upper lip, lowered brows",
    "fear": "raised drawn-together brows, widened eyes, tense lips",
    "happy": "raised cheeks and upward-curved smile corners",
    "neutral": "relaxed facial muscles and level resting expression",
    "sad": "inner brows tilted up, heavier eyelids, downturned lip corners",
    "surprise": "high arched brows, wide eyes, relaxed open jaw",
}


# ---------------------------------------------------------------------------
# Database Persistence for Assistant Conversations (Safe Additive Table)
# ---------------------------------------------------------------------------
_chat_table_ensured = False


def ensure_chat_table() -> None:
    """Create `assistant_messages` table if missing (runs once per process)."""
    global _chat_table_ensured
    if _chat_table_ensured:
        return
    from backend.services.db import is_postgres

    with get_db_cursor(commit=True) as cursor:
        if is_postgres():
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS assistant_messages (
                    id BIGSERIAL PRIMARY KEY,
                    user_id BIGINT NOT NULL REFERENCES users (id) ON UPDATE CASCADE ON DELETE CASCADE,
                    role VARCHAR(16) NOT NULL,
                    emotion VARCHAR(32) NULL,
                    emoji VARCHAR(16) NULL,
                    message_text TEXT NOT NULL,
                    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
        elif _is_sqlite_active():
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS assistant_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    emotion TEXT,
                    emoji TEXT,
                    message_text TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    FOREIGN KEY (user_id) REFERENCES users (id) ON UPDATE CASCADE ON DELETE CASCADE
                )
                """
            )
        else:
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS `assistant_messages` (
                    `id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
                    `user_id` BIGINT UNSIGNED NOT NULL,
                    `role` VARCHAR(16) NOT NULL,
                    `emotion` VARCHAR(32) NULL,
                    `emoji` VARCHAR(16) NULL,
                    `message_text` TEXT NOT NULL,
                    `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (`id`),
                    KEY `idx_assistant_messages_user` (`user_id`, `id`),
                    CONSTRAINT `fk_assistant_messages_user`
                        FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
                        ON UPDATE CASCADE ON DELETE CASCADE
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
                """
            )
    _chat_table_ensured = True


def _is_sqlite_active() -> bool:
    from backend.services.db import is_sqlite
    return is_sqlite()


def save_chat_message(user_id: int, role: str, text: str, emotion: str | None = None, emoji: str | None = None) -> None:
    try:
        ensure_chat_table()
        with get_db_cursor(commit=True) as cursor:
            cursor.execute(
                """
                INSERT INTO assistant_messages (user_id, role, emotion, emoji, message_text)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (int(user_id), role, emotion, emoji, text),
            )
    except Exception:
        # Never block chat reply if optional chat persistence encounters a transient error
        pass


def load_recent_chat_messages(user_id: int, limit: int = 30) -> list[dict]:
    try:
        ensure_chat_table()
        with get_db_cursor(dictionary=True) as cursor:
            cursor.execute(
                """
                SELECT role, emotion, emoji, message_text, created_at
                FROM assistant_messages
                WHERE user_id = %s
                ORDER BY id DESC
                LIMIT %s
                """,
                (int(user_id), int(limit)),
            )
            rows = cursor.fetchall() or []
        rows.reverse()
        out = []
        for r in rows:
            ts = r["created_at"].strftime("%H:%M") if hasattr(r.get("created_at"), "strftime") else ""
            emo = r.get("emotion")
            meta = EMOTION_META.get(emo, {}) if emo else {}
            out.append(
                {
                    "role": r["role"],
                    "text": r["message_text"],
                    "emotion": emo,
                    "emotion_label": meta.get("label", ""),
                    "emoji": r.get("emoji") or meta.get("emoji", ""),
                    "timestamp": ts,
                }
            )
        return out
    except Exception:
        return []


def clear_user_chat_messages(user_id: int) -> None:
    try:
        ensure_chat_table()
        ensure_conversations_table()
        with get_db_cursor(commit=True) as cursor:
            cursor.execute("DELETE FROM assistant_messages WHERE user_id = %s", (int(user_id),))
            cursor.execute("DELETE FROM chatbot_conversations WHERE user_id = %s", (int(user_id),))
    except Exception:
        pass


def ensure_conversations_table() -> None:
    """Safely ensure the paired-turn `chatbot_conversations` table exists."""
    from backend.services.activity_service import ensure_activity_schema_and_views

    ensure_activity_schema_and_views()


def save_conversation_turn(
    user_id: int,
    user_message: str,
    assistant_response: str,
    detected_emotion: str | None = None,
    analysis_id: int | None = None,
) -> None:
    """Persist a paired user->assistant turn into `chatbot_conversations`."""
    try:
        ensure_conversations_table()
        with get_db_cursor(commit=True) as cursor:
            cursor.execute(
                """
                INSERT INTO chatbot_conversations
                    (user_id, analysis_id, detected_emotion, user_message, assistant_response)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (
                    int(user_id),
                    int(analysis_id) if analysis_id is not None else None,
                    (detected_emotion or "")[:32] or None,
                    user_message,
                    assistant_response,
                ),
            )
    except Exception:
        pass


def load_conversations(user_id: int, limit: int = 50) -> list[dict]:
    """Load recent paired turns strictly belonging to `user_id`."""
    try:
        ensure_conversations_table()
        with get_db_cursor(dictionary=True) as cursor:
            cursor.execute(
                """
                SELECT id, user_id, analysis_id, detected_emotion, user_message, assistant_response, created_at
                FROM chatbot_conversations
                WHERE user_id = %s
                ORDER BY id DESC
                LIMIT %s
                """,
                (int(user_id), int(limit)),
            )
            rows = list(reversed(cursor.fetchall() or []))
            return [
                {
                    "id": r["id"],
                    "analysis_id": r.get("analysis_id"),
                    "detected_emotion": r.get("detected_emotion"),
                    "user_message": r.get("user_message"),
                    "assistant_response": r.get("assistant_response"),
                    "created_at": r["created_at"].isoformat() if hasattr(r.get("created_at"), "isoformat") else str(r.get("created_at") or ""),
                }
                for r in rows
            ]
    except Exception:
        return []


# ---------------------------------------------------------------------------
# Intent, Math, Doubt & Emotion Detection Helpers
# ---------------------------------------------------------------------------
_SAFE_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_SAFE_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}


def _eval_ast_node(node: ast.AST) -> int | float:
    if isinstance(node, ast.Expression):
        return _eval_ast_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_UNARY_OPS:
        return _SAFE_UNARY_OPS[type(node.op)](_eval_ast_node(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_BIN_OPS:
        left = _eval_ast_node(node.left)
        right = _eval_ast_node(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 100 or abs(left) > 1e6):
            raise OverflowError("Exponent too large")
        return _SAFE_BIN_OPS[type(node.op)](left, right)
    raise ValueError("Unsupported expression")


def _format_number(val: int | float) -> str:
    if isinstance(val, int):
        return str(val)
    if val.is_integer():
        return str(int(val))
    return f"{val:.6f}".rstrip("0").rstrip(".")


def _try_eval_math(raw: str) -> str | None:
    """Safely evaluate basic arithmetic doubts like '25 * 4 + 10' or '15% of 200'."""
    text = raw.strip().rstrip("?!.").strip()

    # Handle simple percentage queries: "15% of 200"
    pct_match = re.search(
        r"(\d+(?:\.\d+)?)\s*%\s*of\s*(\d+(?:\.\d+)?)",
        text,
        flags=re.IGNORECASE,
    )
    if pct_match:
        pct = float(pct_match.group(1))
        base = float(pct_match.group(2))
        result = (pct / 100.0) * base
        return f"{_format_number(pct)}% of {_format_number(base)} = {_format_number(result)}"

    # Strip common natural-language prefixes
    cleaned = re.sub(
        r"^(?:please\s+)?(?:calculate|compute|solve|evaluate|what\s+is|what's|find|tell\s+me)\s+(?:this\s+(?:math|sum|expression)\s*[:\-]?\s*)?",
        "",
        text,
        flags=re.IGNORECASE,
    ).strip()
    cleaned = cleaned.replace("×", "*").replace("÷", "/").replace("^", "**")
    cleaned = re.sub(r"(\d)\s+plus\s+(\d)", r"\1 + \2", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"(\d)\s+minus\s+(\d)", r"\1 - \2", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"(\d)\s+times\s+(\d)", r"\1 * \2", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"(\d)\s+divided\s+by\s+(\d)", r"\1 / \2", cleaned, flags=re.IGNORECASE)
    cleaned = cleaned.rstrip("= ")

    # Must look strictly like a math expression containing at least one operator
    if not cleaned or not re.fullmatch(r"[\d\s+\-*/%().]+", cleaned):
        return None
    if not re.search(r"[+\-*/%]", cleaned):
        return None
    # Avoid treating dates like "2026-12-29" or phone numbers as math
    if re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", cleaned.strip()):
        return None

    try:
        tree = ast.parse(cleaned, mode="eval")
        result = _eval_ast_node(tree)
        return f"{cleaned} = {_format_number(result)}"
    except ZeroDivisionError:
        return "You cannot divide by zero — division by zero is undefined."
    except OverflowError:
        return "That power is too large to calculate directly. Try a smaller exponent."
    except (SyntaxError, ValueError, TypeError):
        return None


# Built-in concise doubt-clarification knowledge base (no API key required)
GENERAL_DOUBTS: list[tuple[tuple[str, ...], str]] = [
    (
        (r"\bcnn\b", r"\bconvolutional neural network\b"),
        "A CNN (Convolutional Neural Network) is a deep learning model built for images.\n\n"
        "How it works in simple steps:\n"
        "1. Convolution layers: Slide small filters over the image to spot edges, textures, and shapes (like eyes or a smile).\n"
        "2. Pooling layers: Shrink feature maps so the model stays fast and focuses on key patterns.\n"
        "3. Dense + Softmax layers: Combine features and output a percentage for each class (all 7 emotions add up to 100%).\n\n"
        "In this project, your trained CNN analyzes a 48×48 grayscale face crop from FER-2013.",
    ),
    (
        (r"\boverfit", r"\bunderfit"),
        "Overfitting vs Underfitting:\n\n"
        "• Overfitting: The model memorizes training images (high train accuracy, low val/test accuracy). Fixes: data augmentation, dropout, weight decay, early stopping, or more data.\n"
        "• Underfitting: The model is too simple or hasn't trained enough (low accuracy on both train and test). Fixes: train longer, tune learning rate, or add model capacity.",
    ),
    (
        (r"\bepoch\b", r"\bbatch size\b", r"\blearning rate\b"),
        "Key ML Training Terms:\n\n"
        "• Epoch: One complete pass over the entire training dataset.\n"
        "• Batch size: How many images the model looks at before updating its weights once (e.g., 32 or 64).\n"
        "• Learning rate: How big each weight update step is. Too high = unstable; too low = very slow learning.",
    ),
    (
        (r"\bprecision\b", r"\brecall\b", r"\bf1[- ]?score\b", r"\bconfusion matrix\b"),
        "Evaluation Metrics Explained Simply:\n\n"
        "• Accuracy: Overall % of correct predictions (can hide weakness on rare classes like Disgust).\n"
        "• Precision: Out of everything predicted as X, how many were truly X?\n"
        "• Recall: Out of all truly X images, how many did the model catch?\n"
        "• F1-score: Balance between precision and recall.\n"
        "• Confusion Matrix: Grid showing exact correct predictions and which classes get mixed up.",
    ),
    (
        (r"\bclass imbalance\b", r"\bclass weight"),
        "Class imbalance happens when one category has way fewer images than others (in FER-2013, Disgust is much smaller than Happy).\n\n"
        "Why it matters: A model can get high accuracy by mostly predicting the big classes and ignoring the rare one.\n"
        "Fix used here: Class weights give rare classes a higher penalty during training so the CNN pays fairer attention to them.",
    ),
    (
        (r"\bgrad[- ]?cam\b", r"\bheatmap\b"),
        "Grad-CAM (Gradient-weighted Class Activation Mapping) highlights which regions of the face pushed the CNN toward its predicted expression.\n\n"
        "Warmer colors (red/yellow) show higher influence (e.g., mouth corners for Happy, brows/eyes for Surprise or Angry). It helps make AI predictions easier to understand visually.",
    ),
    (
        (r"\byunet\b", r"\bface detection\b", r"\bopencv\b"),
        "In this project, OpenCV 5 uses the YuNet deep-learning face detector (`face_detection_yunet_2023mar.onnx`) to locate faces (up to 8 per photo), crop each face with padding, convert it to 48×48 grayscale, and pass it to the CNN.",
    ),
    (
        (r"\bpython\b.*\b(list|tuple|dict|set)\b", r"\bdifference between list and tuple\b"),
        "Python Data Structures (quick comparison):\n\n"
        "• List `[1, 2]`: Ordered, mutable (can add/change items), allows duplicates.\n"
        "• Tuple `(1, 2)`: Ordered, immutable (fixed after creation), slightly faster.\n"
        "• Set `{1, 2}`: Unordered, unique items only — great for removing duplicates.\n"
        "• Dict `{'a': 1}`: Key-value pairs for fast lookups by key.",
    ),
    (
        (r"\boop\b", r"\bobject[- ]oriented\b", r"\bclass vs object\b"),
        "Object-Oriented Programming (OOP) in 4 quick concepts:\n\n"
        "• Class vs Object: A class is the blueprint; an object is a real instance built from it.\n"
        "• Encapsulation: Bundling data and methods together and hiding internal details.\n"
        "• Inheritance: Reusing and extending behavior from a parent class.\n"
        "• Polymorphism: Different classes sharing the same method name with their own behavior.",
    ),
    (
        (r"\brecursion\b",),
        "Recursion is when a function solves a problem by calling itself on a smaller version of the same problem.\n\n"
        "Every working recursive function needs two parts:\n"
        "1. Base case: When to stop (prevents infinite recursion).\n"
        "2. Recursive step: Break the problem smaller and call the function again.",
    ),
    (
        (r"\bflask\b", r"\brest api\b", r"\bwhat is an api\b"),
        "APIs & Flask:\n\n"
        "• API (Application Programming Interface): A structured way for a frontend or mobile app to send requests to a backend and receive data (usually JSON).\n"
        "• Flask: A lightweight Python web framework that maps URL routes (like `/analyze` or `/assistant/message`) to Python functions, renders HTML templates, and connects to the database.",
    ),
    (
        (r"\bsql\b", r"\bsqlite\b", r"\bmysql\b", r"\bdatabase\b"),
        "SQL, SQLite & MySQL:\n\n"
        "• SQL: Language used to create tables, insert, query, update, and delete structured data.\n"
        "• SQLite: Serverless file-based database (`database/app.db`) — zero setup, ideal for local apps (currently active here).\n"
        "• MySQL: Dedicated database server — great for multi-user production deployments. This project keeps schemas for both!",
    ),
    (
        (r"\bcsrf\b", r"\bpassword hash", r"\bscrypt\b"),
        "Security Basics Used in This App:\n\n"
        "• Password hashing (`scrypt`): Converts passwords into one-way salted hashes so even if a database is read, real passwords stay hidden.\n"
        "• CSRF token: A secret per-session token checked on POST forms so malicious external sites cannot trigger actions on your behalf.\n"
        "• Parameterized SQL: Prevents SQL injection by separating SQL structure from user input.",
    ),
    (
        (r"\bhtml\b.*\bcss\b", r"\bjavascript\b.*\bhtml\b", r"\bdifference between html and css\b"),
        "Frontend Trio:\n\n"
        "• HTML5: Structure and content (headings, forms, buttons, images).\n"
        "• CSS3: Visual styling, layout, spacing, colors, and mobile responsiveness.\n"
        "• JavaScript: Interactivity (live camera, fetch calls, charts, typing indicators, dynamic UI updates).",
    ),
    (
        (r"\bgit\b", r"\bgithub\b"),
        "Git Basics You Use Every Day:\n\n"
        "• `git status` — see modified and untracked files.\n"
        "• `git add .` — stage changes for the next snapshot.\n"
        "• `git commit -m \"msg\"` — save a checkpoint with a clear note.\n"
        "• `git pull` / `git push` — sync with a remote repo like GitHub.\n"
        "• `git branch` / `git checkout -b feature` — work safely on a separate branch.",
    ),
    (
        (r"\bhow to debug\b", r"\bdebugging\b", r"\bmy code (?:is not working|doesn't work|has a bug)\b"),
        "A fast 5-step debugging routine:\n\n"
        "1. Read the exact error message and line number (last lines of the traceback).\n"
        "2. Reproduce the bug with the smallest possible input.\n"
        "3. Check assumptions (print variable types, values, and paths right before the failing line).\n"
        "4. Fix one thing at a time and re-test.\n"
        "5. If you paste the exact error message here (with Gemini AI enabled), I can walk through it line by line.",
    ),
    (
        (r"\bhow to study\b", r"\bstudy tip", r"\bactive recall\b", r"\bspaced repetition\b", r"\bmemorize\b"),
        "4 Evidence-Backed Ways to Study Smarter:\n\n"
        "1. Active Recall: Close the book and write or explain what you remember — testing beats re-reading.\n"
        "2. Spaced Repetition: Review hard topics on Day 1, Day 3, Day 7, and Day 14.\n"
        "3. Feynman Technique: Explain the concept aloud in simple words; any gap shows what to re-study.\n"
        "4. Pomodoro Blocks: 25 minutes focused study + 5-minute real break (no scrolling).",
    ),
    (
        (r"\btime management\b", r"\bstop procrastinat", r"\bmanage my time\b", r"\bhow to focus\b"),
        "Simple Time Management That Actually Sticks:\n\n"
        "1. Pick Your Top 3: Write only 3 must-finish tasks for today.\n"
        "2. Time-Block the Hardest One First: Tackle your most important task during your best energy window.\n"
        "3. 5-Minute Start Rule: Commit to just 5 minutes to break procrastination friction.\n"
        "4. Hide Distractions: Put the phone in another room or mute notifications during work blocks.",
    ),
    (
        (r"\bresume\b", r"\bcv\b"),
        "Quick Resume Checklist:\n\n"
        "1. Keep it to 1 page (for students / early-career) with clean headings.\n"
        "2. Start bullet points with action verbs (Built, Trained, Reduced, Automated).\n"
        "3. Add real numbers where true (e.g., \"Trained CNN on 35,887 FER-2013 images\").\n"
        "4. Tailor keywords to the role you are applying for.\n"
        "5. Proofread twice and export as PDF.",
    ),
    (
        (r"\binstall\b.*\b(android|phone|app|pwa)\b", r"\bmobile app\b", r"\buse on phone\b"),
        "How to Use / Install This App on Android:\n\n"
        "1. Run `start_mobile.bat` on your PC so Flask listens on your local Wi-Fi.\n"
        "2. Connect your phone to the same Wi-Fi and open the printed `http://<your-ip>:5000` URL in Chrome.\n"
        "3. Tap Chrome's menu (⋮) → \"Add to Home screen\" or \"Install app\".\n"
        "4. Note: Live webcam on phone browsers may require HTTPS or uploading a photo from the camera directly.",
    ),
    (
        (r"\bpdf report\b", r"\bdownload report\b", r"\bcompare\b.*\b(photo|selfie|image)\b"),
        "Using Reports & Compare:\n\n"
        "• Reports page (`/reports`): Generate a full 9-section PDF summary (with real charts and stats) or download an individual analysis PDF.\n"
        "• Compare Photos (`/compare`): Pick two saved analyses to compare predicted expressions and all 7 confidence bars side by side.",
    ),
]


def _answer_general_doubt(q: str) -> str | None:
    """Return a concise, accurate built-in answer for common coding/ML/study/app doubts."""
    for patterns, answer in GENERAL_DOUBTS:
        if any(re.search(pat, q) for pat in patterns):
            return answer
    return None


def _build_gemini_system_prompt(user_id: int) -> str:
    """Build a clear, safety-aware Gemini system prompt grounded in real user DB stats."""
    lines = [
        "You are the Emotion AI Assistant inside the 'Emotion-Based Selfie Analyzer' web application.",
        "Your job is to clearly, accurately, and thoroughly answer ANY doubt the user asks — "
        "including academics, coding, math, science, career, general knowledge, writing, everyday "
        "decisions, and questions about this app.",
        "",
        "Behavior rules:",
        "- Give direct, well-structured, easy-to-understand answers using simple English.",
        "- Use plain text with short paragraphs, numbered steps, or '•' bullets (avoid heavy markdown like ** or ###).",
        "- When the user shares feelings or a stressful situation, respond empathetically with practical actionable steps — never just a definition of the emotion.",
        "- Never invent user statistics. Only use the verified stats below if relevant.",
        "- Never diagnose medical or mental-health conditions.",
        "- Never claim facial-expression predictions prove someone's actual feelings or mental state.",
        "- If you don't know a live real-time fact (like today's live weather or breaking news), say so honestly instead of guessing.",
    ]

    try:
        stats = get_user_dashboard_stats(user_id)
        total = stats["total_analyses"]
        if total > 0:
            top = stats.get("top_emotion")
            latest = stats.get("latest_analysis")
            lines.append("")
            lines.append("Verified real stats for this logged-in user (use only if asked):")
            lines.append(f"- Total selfies analyzed: {total}")
            if top:
                lines.append(f"- Most frequent prediction: {top['display_label']} ({top['occurrence_count']} times)")
            if latest:
                conf = (
                    f"{float(latest['confidence_score']) * 100:.2f}%"
                    if latest.get("confidence_score") is not None
                    else "N/A"
                )
                lines.append(
                    f"- Latest analysis: #{latest['id']} predicted {latest.get('emotion_label')} ({conf}) "
                    f"on {latest.get('analysis_date') or ''}".strip()
                )
        else:
            lines.append("")
            lines.append("Verified real stats: This user currently has 0 selfie analyses recorded.")
    except Exception:
        pass

    return "\n".join(lines)


def _is_crisis(text: str) -> bool:
    return any(re.search(pat, text) for pat in CRISIS_PATTERNS)


def _detect_emotion(text: str) -> tuple[str | None, int]:
    """Return `(best_emotion, score)` by scanning situation & feeling language."""
    scores: dict[str, int] = {k: 0 for k in EMOTION_KEYWORDS}
    for emotion, keywords in EMOTION_KEYWORDS.items():
        for kw in keywords:
            if " " in kw:
                if kw in text:
                    scores[emotion] += 2
            elif re.search(rf"\b{re.escape(kw)}\w*\b", text):
                scores[emotion] += 1

    # Strong situational hints even when emotion words aren't explicitly stated
    if re.search(r"\b(exam|test|quiz|interview|stage|presentation|speech|viva)\b", text):
        if re.search(r"\b(not prepared|unprepared|scared|nervous|afraid|fear|handle|calm|help|fail|panic|stress)\b", text):
            scores["fear"] += 3
    if re.search(r"\b(ignored|ghosted|left out|breakup|rejected|failed|lonely|homesick)\b", text):
        scores["sad"] += 2
    if re.search(r"\b(insulted|disrespected|mocked|blamed me|unfair|yelled at|argument)\b", text):
        scores["angry"] += 2
    if re.search(r"\b(unexpected|suddenly|caught off guard|out of nowhere|last minute)\b", text):
        scores["surprise"] += 2
    if re.search(r"\b(toxic|creepy|harassed|uncomfortable|dirty|gross|unhygienic)\b", text):
        scores["disgust"] += 2
    if re.search(r"\b(passed|promoted|won|achieved|got the job|graduated|celebrat)\b", text):
        scores["happy"] += 2

    best = max(scores, key=scores.get)
    if scores[best] == 0:
        return None, 0
    return best, scores[best]


def _pick_situation(emotion: str, text: str) -> dict:
    candidates = [s for s in SITUATIONS if s["emotion"] == emotion]
    best_match = None
    best_hits = 0
    for sit in candidates:
        hits = sum(1 for kw in sit["keywords"] if kw in text)
        if hits > best_hits:
            best_hits = hits
            best_match = sit
    if best_match is not None:
        return best_match
    return candidates[-1]  # general fallback for that specific emotion


def _find_situation_by_id(sit_id: str | None) -> dict | None:
    if not sit_id:
        return None
    return next((s for s in SITUATIONS if s["id"] == sit_id), None)


def _is_analytics_query(q: str) -> bool:
    if "difference between" in q and len(_mentioned_emotions(q)) >= 2:
        return True
    patterns = (
        r"\bhow many selfies\b",
        r"\btotal (?:selfies|analyses|count)\b",
        r"\bmy (?:analysis )?history\b",
        r"\bprevious (?:analysis|analyses|records)\b",
        r"\bmost frequent(?:ly)?\b",
        r"\bmy (?:emotion )?stat",
        r"\bmy analytics\b",
        r"\bweekly activity\b",
        r"\bwhat is my latest\b",
        r"\bexplain my latest\b",
        r"\blatest (?:prediction|analysis|result)\b",
        r"\bconfidence percentage\b",
        r"\bwhat does confidence mean\b",
        r"\bseven (?:facial|emotion|categories|classes)\b",
        r"\ball 7 (?:categories|classes|emotions)\b",
        r"\bexplain analysis\s*#?\d+",
        r"\bfer[- ]?2013\b",
    )
    return any(re.search(pat, q) for pat in patterns)


def _mentioned_emotions(text: str) -> list[str]:
    return [slug for slug, _ in ALL_CLASSES if re.search(rf"\b{re.escape(slug)}\b", text)]


def _handle_analytics_query(user_id: int, q: str, ctx: dict) -> tuple[str, dict, str]:
    stats = get_user_dashboard_stats(user_id)
    total = stats["total_analyses"]

    # Pairwise difference (only when explicitly asked to compare)
    mentioned = _mentioned_emotions(q)
    if len(mentioned) >= 2 and "difference" in q:
        a, b = mentioned[0], mentioned[1]
        ctx["last_topic"] = "comparison"
        return (
            f"Quick difference between {a.capitalize()} and {b.capitalize()}:\n"
            f"• {a.capitalize()}: {EXPRESSION_CUES[a]}.\n"
            f"• {b.capitalize()}: {EXPRESSION_CUES[b]}.\n\n"
            f"{DISCLAIMER_SHORT}",
            ctx,
            "analytics",
        )

    if "confidence" in q:
        ctx["last_topic"] = "confidence"
        msg = (
            "The model outputs 7 percentages that add up to 100%. Each percentage shows how "
            "closely the 48×48 grayscale face crop matched that expression's visual patterns "
            "from FER-2013.\n\n"
            "• High score (e.g., 75%+): clear visual match.\n"
            "• Split scores (e.g., 42% vs 36%): mixed expression, lighting, or head angle.\n\n"
            f"{DISCLAIMER_SHORT}"
        )
        latest = stats.get("latest_analysis")
        if latest and latest.get("confidence_score") is not None:
            msg += (
                f"\n\nIn your latest analysis (#{latest['id']}), the top prediction was "
                f"{latest.get('emotion_label')} at {float(latest['confidence_score']) * 100:.2f}%."
            )
        return msg, ctx, "analytics"

    if any(k in q for k in ("seven", "all 7", "fer-2013", "fer2013")):
        ctx["last_topic"] = "categories"
        lines = ["The 7 expression categories supported by this app:"]
        for slug, label in ALL_CLASSES:
            lines.append(f"• {EMOTION_META[slug]['emoji']} {label}: {EXPRESSION_CUES[slug]}.")
        lines.append("\nYou can also tell me how you're feeling about a real situation, and I'll give practical support!")
        return "\n".join(lines), ctx, "analytics"

    # Specific analysis ID
    id_match = re.search(r"analysis\s*#?(\d+)", q)
    if id_match:
        aid = int(id_match.group(1))
        detail = get_analysis_for_user(analysis_id=aid, user_id=user_id)
        if not detail:
            return f"I couldn't find analysis #{aid} under your account.", ctx, "analytics"
        emo = (detail.get("emotion_name") or "neutral").lower()
        ctx.update({"last_topic": "latest", "last_analysis_id": aid, "last_emotion": emo})
        sit = _pick_situation(emo, "")
        lines = [
            f"Analysis #{detail['id']} ({detail['analysis_date']} {detail['analysis_time']}):",
            f"• Predicted expression: {detail.get('emotion_label')} "
            f"({detail['confidence_percent']:.2f}% confidence)" if detail.get("confidence_percent") is not None else "",
            "",
            "All 7 scores:",
        ]
        for p in detail.get("probabilities") or []:
            lines.append(f"  - {p['display_label']}: {p['confidence_percent']:.2f}%")
        lines.append(f"\nHelpful tip based on that predicted expression:\n{sit['followup']}")
        lines.append(f"\n{DISCLAIMER_SHORT}")
        return "\n".join([x for x in lines if x is not None]), ctx, emo

    if any(k in q for k in ("latest", "last prediction", "most recent")):
        latest = stats.get("latest_analysis")
        if not latest:
            return (
                "You don't have any recorded selfie analyses yet. Once you analyze a selfie, "
                "I'll show your real score breakdown and supportive tips right here!",
                ctx,
                "analytics",
            )
        detail = get_analysis_for_user(analysis_id=int(latest["id"]), user_id=user_id)
        if not detail:
            return "Could not load your latest analysis record right now.", ctx, "analytics"
        emo = (detail.get("emotion_name") or "neutral").lower()
        ctx.update({"last_topic": "latest", "last_analysis_id": detail["id"], "last_emotion": emo})
        sit = _pick_situation(emo, "")
        lines = [
            f"Your latest analysis (#{detail['id']} — {detail['original_filename']}, "
            f"{detail['analysis_date']} {detail['analysis_time']}):",
            f"• Predicted expression: {detail.get('emotion_label')} ({detail['confidence_percent']:.2f}%)"
            if detail.get("confidence_percent") is not None else f"• Predicted expression: {detail.get('emotion_label')}",
            "",
            "Score breakdown:",
        ]
        for p in detail.get("probabilities") or []:
            lines.append(f"  - {p['display_label']}: {p['confidence_percent']:.2f}%")
        lines.append(f"\nSupportive suggestion (if this matches how you feel):\n{sit['followup']}")
        lines.append(f"\n{DISCLAIMER_SHORT}")
        return "\n".join(lines), ctx, emo

    if any(k in q for k in ("history", "previous", "past")):
        rows = get_filtered_history(user_id=user_id, limit=8)
        if not rows:
            return "Your analysis history is currently empty (0 records).", ctx, "analytics"
        lines = [f"Your recent analyses ({len(rows)} of {total} total):"]
        for r in rows:
            when = r["analyzed_at"].strftime("%Y-%m-%d %H:%M") if r.get("analyzed_at") else "—"
            conf = f"{float(r['confidence_score']) * 100:.1f}%" if r.get("confidence_score") is not None else "—"
            lines.append(f"• #{r['id']} | {when} | {r.get('emotion_label') or '—'} ({conf}) — {r['original_filename']}")
        return "\n".join(lines), ctx, "analytics"

    if any(k in q for k in ("how many", "total")):
        return (
            f"You have analyzed {total} selfie{'s' if total != 1 else ''} so far "
            f"(Happy: {stats['happy_count']}, Sad: {stats['sad_count']}, Angry: {stats['angry_count']}; "
            f"last 7 days: {stats['summary']['analyses_last_7_days']}).",
            ctx,
            "analytics",
        )

    if any(k in q for k in ("most frequent", "most often")):
        top = stats.get("top_emotion")
        if not top:
            return "You don't have any recorded analyses yet, so there's no most frequent expression.", ctx, "analytics"
        pct = round((top["occurrence_count"] / total) * 100.0, 1) if total > 0 else 0.0
        return (
            f"Your most frequently predicted expression is {top['display_label']} "
            f"({top['occurrence_count']} of {total} analyses, {pct}%).\n\n{DISCLAIMER_SHORT}",
            ctx,
            top["name"].lower(),
        )

    # General stats / weekly activity
    if total == 0:
        return "You have 0 recorded analyses so far. Upload or capture a selfie to build real statistics!", ctx, "analytics"
    s = stats["summary"]
    avg_c = f"{s['avg_confidence_percent']:.2f}%" if s.get("avg_confidence_percent") is not None else "N/A"
    lines = [
        f"Your Real Emotion Statistics ({total} total):",
        f"• Last 7 days: {s['analyses_last_7_days']} | Active days (30d): {s['active_days_last_30']}",
        f"• Average top confidence: {avg_c}",
    ]
    for it in stats["emotion_stats"]:
        lines.append(f"  - {it['display_label']}: {it['count']} ({it['percentage']}%)")
    lines.append(f"\n{DISCLAIMER_SHORT}")
    return "\n".join(lines), ctx, "analytics"


def build_support_for_analysis(user_id: int, analysis_id: int) -> tuple[str, str, dict]:
    """Generate empathetic, practical support based on a real saved selfie prediction."""
    detail = get_analysis_for_user(analysis_id=analysis_id, user_id=user_id)
    if not detail:
        return (
            "I couldn't find that analysis record under your account.",
            "general",
            {},
        )
    emo = (detail.get("emotion_name") or "neutral").lower()
    if emo not in EMOTION_KEYWORDS:
        emo = "neutral"

    sit = _pick_situation(emo, "")
    pct = f"{detail['confidence_percent']:.1f}%" if detail.get("confidence_percent") is not None else "N/A"
    emoji = EMOTION_META[emo]["emoji"]
    openings = {
        "sad": (
            f"I noticed that your facial expression appears sad ({pct} confidence). "
            "Would you like to talk about what's happening? I'm here to support you."
        ),
        "fear": (
            f"It looks like your facial expression may indicate fear ({pct} confidence). "
            "Would you like to share what's worrying you? Let's work through it together."
        ),
        "angry": (
            f"Your facial expression appears tense or angry ({pct} confidence). "
            "If something frustrated you, feel free to share—we can pause and work through it calmly."
        ),
        "happy": (
            f"Your facial expression looks happy ({pct} confidence)! {emoji} "
            "What positive moment are you celebrating today?"
        ),
        "surprise": (
            f"Your facial expression appears surprised ({pct} confidence)! "
            "Did something unexpected happen? Take a moment and tell me about it if you'd like."
        ),
        "disgust": (
            f"Your facial expression may indicate discomfort or disgust ({pct} confidence). "
            "If something bothered you, we can talk through setting healthy boundaries."
        ),
        "neutral": (
            f"Hi! Your facial expression appears calm or neutral ({pct} confidence). "
            "How is your day going so far? We can chat or set a small goal for today."
        ),
    }
    intro = (
        f"Based on selfie analysis #{detail['id']} ({emoji} {detail.get('emotion_label')} — {pct}):\n"
        f"{openings.get(emo, openings['neutral'])}\n\n"
    )
    body = sit["build"]("")
    ctx = {"last_emotion": emo, "last_situation": sit["id"], "last_topic": "support", "last_analysis_id": int(detail["id"])}
    return f"{intro}{body}\n\n{DISCLAIMER_SHORT}", emo, ctx


def answer_with_meta(
    user_id: int,
    question: str,
    context: dict | None = None,
) -> tuple[str, dict, dict]:
    """
    Main entry point returning `(reply_text, new_context, emotion_meta)`.
    `emotion_meta` contains `{"emotion": slug, "label": ..., "emoji": ...}`.
    """
    raw = (question or "").strip()
    q = raw.lower()
    ctx = dict(context or {})

    def _pack(reply: str, emo_key: str) -> tuple[str, dict, dict]:
        meta = EMOTION_META.get(emo_key, EMOTION_META["general"])
        return reply, ctx, {"emotion": emo_key, "label": meta["label"], "emoji": meta["emoji"]}

    if not q:
        return _pack(
            "Tell me what's on your mind — whether it's an exam, work stress, an argument, "
            "good news, or a question about your selfie results. I'm here to help!",
            "general",
        )

    # 1. Crisis / immediate danger always takes highest priority (never delegated to LLM)
    if _is_crisis(q):
        ctx["last_topic"] = "crisis"
        return _pack(
            "I'm really sorry you're going through something this heavy right now. Please know "
            "you don't have to carry this alone, and immediate human support is far more important "
            "than anything on a screen.\n\n"
            "Please reach out right away:\n"
            "• Call a trusted friend, family member, or someone nearby and tell them how you feel.\n"
            "• If you are in immediate danger, contact your local emergency services (e.g., 112 in India / 911 in the US).\n"
            "• India Crisis Helplines: Tele-MANAS (14416 or 1-800-891-4416, 24×7 free) or Kiran (1800-599-0019).\n"
            "• International: Find free confidential helplines at findahelpline.com.\n\n"
            "Reaching out to a real person who cares — right now — is a strong and brave step.",
            "crisis",
        )

    # 2. Exact real-data analytics questions (never hallucinated)
    if _is_analytics_query(q):
        reply, ctx, emo_key = _handle_analytics_query(user_id=user_id, q=q, ctx=ctx)
        return _pack(reply, emo_key)

    # 3. Exact safe math evaluation (fast, zero API cost, 100% deterministic)
    math_reply = _try_eval_math(raw)
    if math_reply is not None:
        ctx["last_topic"] = "math"
        return _pack(math_reply, "doubt")

    # 4. Real Gemini AI mode (when GEMINI_API_KEY is configured in .env) — answers ANY doubt
    if is_gemini_configured():
        # Preserve warm greeting/thanks speed without burning an API call
        if not re.fullmatch(r"(thanks|thank you|thx|tq|that helped|got it|okay thanks|ok thank you|hi|hello|hey|hii|good morning|good afternoon|good evening)[!.,\s]*", q):
            recent_history = load_recent_chat_messages(user_id, limit=10)
            gemini_reply = ask_gemini(
                question=raw,
                system_prompt=_build_gemini_system_prompt(user_id),
                recent_history=recent_history,
            )
            if gemini_reply:
                ctx["last_topic"] = "gemini_ai"
                return _pack(gemini_reply, "ai")

    # 5. Thanks / Warm closing
    if re.fullmatch(r"(thanks|thank you|thx|tq|that helped|got it|okay thanks|ok thank you)[!.,\s]*", q):
        return _pack(
            "You're very welcome! I'm glad I could help. Whenever another doubt or situation comes up — "
            "or you want to check your selfie analysis results — just send a message. Take care!",
            ctx.get("last_emotion") or "happy",
        )

    # 6. Greeting
    if re.fullmatch(r"(hi|hello|hey|hii|good morning|good afternoon|good evening)[!.,\s]*", q):
        ctx["last_topic"] = "greeting"
        mode_note = (
            "Gemini AI is active, so you can ask me ANY doubt!"
            if is_gemini_configured()
            else "Ask me any situation, math question, coding/ML/study doubt, or selfie analytics question!"
        )
        return _pack(
            "Hello! I'm your Emotion AI Assistant — here to clarify your doubts, support you "
            "through everyday situations, and explain your real selfie analysis history.\n\n"
            f"{mode_note}\nWhat would you like to ask?",
            "general",
        )

    # 7. Context-aware follow-up (including exam failure -> "can you help me?")
    if re.search(r"\b(failed|fail|did not pass|didn'?t pass|flunked)\b", q) and re.search(r"\b(exam|examination|test|paper|subject|course)\b", q):
        ctx["last_emotion"] = "sad"
        ctx["last_situation"] = "exam_failed"
        ctx["last_topic"] = "support"
        return _pack(
            "I understand that failing an examination can feel deeply disappointing — especially "
            "when you worked hard or hoped for a different result. Remember: one examination does "
            "not define your abilities or your future.\n\n"
            "When you're ready, we can:\n"
            "• Identify the 2–3 topics that felt toughest.\n"
            "• Break them into a realistic, stress-free study plan.\n"
            "• Build small daily revision wins.\n\n"
            "Would you like me to help you build a simple study timetable?",
            "sad",
        )

    if ctx.get("last_situation") == "exam_failed" and re.search(
        r"\b(can you help|help me|yes|please|timetable|study plan|make a plan|how do i start|what should i do)\b",
        q,
    ):
        ctx["last_topic"] = "study_plan"
        return _pack(
            "Absolutely! Let's build a simple, achievable recovery plan — one subject at a time:\n\n"
            "1. List Weak Topics (15 min): Write down only the chapters where you lost the most marks.\n"
            "2. Daily 45/15 Blocks: Study one focused topic for 45 minutes, then take a real 15-minute break.\n"
            "3. Active Recall Over Re-reading: Close the book and write key points or solve 2 past questions.\n"
            "4. Track One Win Per Day: Finish one small topic daily to rebuild momentum and confidence.\n"
            "5. Talk & Reset: Ask a teacher, classmate, or trusted friend to explain the single hardest concept.\n\n"
            "Tell me which subject or topic you want to start with first!",
            "sad",
        )

    if ctx.get("last_situation") and re.search(
        r"\b(more tip|another tip|what else|still nervous|still scared|still sad|still angry|what should i say|how do i start|tell me more|more advice|can you help|help me|what should i do)\b",
        q,
    ):
        prev_sit = _find_situation_by_id(ctx.get("last_situation"))
        if prev_sit:
            emo = prev_sit["emotion"]
            return _pack(
                f"Here's a practical next step for what you shared:\n\n{prev_sit['followup']}\n\n"
                "Take it one step at a time — tell me more if you'd like to adjust the plan.",
                emo,
            )

    # 8. Detect emotion + specific real-life situation (all 7 FER-2013 categories)
    detected_emotion, score = _detect_emotion(q)
    if detected_emotion is not None and score > 0:
        sit = _pick_situation(detected_emotion, q)
        ctx["last_emotion"] = detected_emotion
        ctx["last_situation"] = sit["id"]
        ctx["last_topic"] = "support"
        return _pack(sit["build"](raw), detected_emotion)

    # 9. If user asks "help me" / "what should I do" with no explicit emotion, use context or latest selfie
    if re.search(r"\b(help me|what should i do|give me advice|support me|cheer me up|how do i handle|how can i deal)\b", q):
        if ctx.get("last_emotion") in EMOTION_KEYWORDS:
            emo = ctx["last_emotion"]
            sit = _pick_situation(emo, q)
            ctx["last_situation"] = sit["id"]
            return _pack(sit["build"](raw), emo)

        stats = get_user_dashboard_stats(user_id)
        latest = stats.get("latest_analysis")
        if latest and latest.get("id"):
            reply, emo, new_ctx = build_support_for_analysis(user_id, int(latest["id"]))
            ctx.update(new_ctx)
            return _pack(reply, emo)

    # 10. Built-in conversational helpers (identity, date/time, jokes, quotes, unit conversion, knowledge)
    smart_reply = _answer_conversational_builtin(q, raw)
    if smart_reply is not None:
        reply_text, tag = smart_reply
        ctx["last_topic"] = tag
        return _pack(reply_text, tag if tag in EMOTION_META else "doubt")

    doubt_reply = _answer_general_doubt(q)
    if doubt_reply is not None:
        ctx["last_topic"] = "doubt"
        return _pack(doubt_reply, "doubt")

    # 11. Free zero-API-key Wikipedia factual summary lookup (real sourced facts for general questions)
    if len(raw) >= 4 and len(raw.split()) <= 14:
        wiki = lookup_wikipedia_summary(raw)
        if wiki is not None:
            summary, url = wiki
            ctx["last_topic"] = "knowledge"
            return _pack(
                f"{summary}\n\nSource: {url}\n"
                "(Want deeper multi-turn answers or creative writing? Add a free GEMINI_API_KEY in `.env`.)",
                "doubt",
            )

    # 12. Honest, helpful fallback (never dead-end; points to Gemini AI for unlimited open-ended chat)
    if is_gemini_configured():
        return _pack(
            "I couldn't reach the Gemini AI service right now (check your internet connection or "
            "GEMINI_API_KEY in `.env`), so I answered in Built-In Mode.\n\n"
            f"About \"{raw[:80]}\": try rephrasing it as a short factual topic (like \"What is photosynthesis?\"), "
            "a math calculation, a coding/ML doubt, or tell me how you're feeling today.",
            "general",
        )

    return _pack(
        f"I received your question: \"{raw[:100]}\".\n\n"
        "I'm currently running in Built-In Mode (no GEMINI_API_KEY is configured yet), and I couldn't "
        "find an exact offline match or web summary for that phrasing right now.\n\n"
        "Try asking me:\n"
        "• General knowledge (e.g., \"Who is Albert Einstein?\" or \"What is photosynthesis?\")\n"
        "• Math & conversions (e.g., \"25 * 4 + 10\", \"15% of 200\", \"100 C to F\")\n"
        "• Jokes, quotes, fun facts, date/time, coding, ML, Flask, SQL & study tips\n"
        "• All 7 emotional situations or your real selfie analysis history\n\n"
        "Tip: For unlimited generative AI answers on ANY prompt (essays, code writing, creative stories), "
        "add GEMINI_API_KEY=your_key from https://aistudio.google.com/apikey to `.env` and restart.",
        "general",
    )


_JOKES = (
    "Why do programmers prefer dark mode? Because light attracts bugs!",
    "Why was the computer cold? It left its Windows open.",
    "Why did the SQL query walk out of the bar? Because it couldn't find a table to join!",
    "Why do Python developers wear glasses? Because they don't C#.",
    "Parallel lines have so much in common — it's a shame they'll never meet.",
)

_FUN_FACTS = (
    "Honey never spoils — edible 3,000-year-old jars of honey have been found in ancient Egyptian tombs.",
    "Octopuses have three hearts and blue copper-based blood.",
    "A day on Venus is longer than a year on Venus because it rotates very slowly.",
    "Bananas are botanically berries, while strawberries are not!",
    "Your brain uses roughly 20% of your body's energy even though it is only about 2% of your weight.",
)


def _try_unit_conversion(q: str) -> str | None:
    m = re.search(
        r"(-?\d+(?:\.\d+)?)\s*(?:°\s*)?(c|celsius|f|fahrenheit|km|kilometer|kilometers|mi|mile|miles|kg|kilogram|kilograms|lb|lbs|pound|pounds|m|meter|meters|ft|foot|feet)\s+(?:to|in|into)\s+(?:°\s*)?(c|celsius|f|fahrenheit|km|kilometer|kilometers|mi|mile|miles|kg|kilogram|kilograms|lb|lbs|pound|pounds|m|meter|meters|ft|foot|feet)\b",
        q,
    )
    if not m:
        return None
    val = float(m.group(1))
    u1, u2 = m.group(2), m.group(3)
    norm = {
        "c": "c", "celsius": "c", "f": "f", "fahrenheit": "f",
        "km": "km", "kilometer": "km", "kilometers": "km", "mi": "mi", "mile": "mi", "miles": "mi",
        "kg": "kg", "kilogram": "kg", "kilograms": "kg", "lb": "lb", "lbs": "lb", "pound": "lb", "pounds": "lb",
        "m": "m", "meter": "m", "meters": "m", "ft": "ft", "foot": "ft", "feet": "ft",
    }
    a, b = norm[u1], norm[u2]
    if a == b:
        return f"{val:g} {a.upper()} = {val:g} {b.upper()}"
    conv = {
        ("c", "f"): (val * 9 / 5 + 32, "°C", "°F"),
        ("f", "c"): ((val - 32) * 5 / 9, "°F", "°C"),
        ("km", "mi"): (val * 0.621371, "km", "miles"),
        ("mi", "km"): (val / 0.621371, "miles", "km"),
        ("kg", "lb"): (val * 2.20462, "kg", "lbs"),
        ("lb", "kg"): (val / 2.20462, "lbs", "kg"),
        ("m", "ft"): (val * 3.28084, "m", "ft"),
        ("ft", "m"): (val / 3.28084, "ft", "m"),
    }
    res = conv.get((a, b))
    if not res:
        return None
    out, la, lb = res
    return f"Conversion: {val:g} {la} = {out:.2f} {lb}"


def _answer_conversational_builtin(q: str, _raw: str) -> tuple[str, str] | None:
    if re.search(r"\b(how are you|how's it going|how are u|how do you feel)\b", q):
        return (
            "I'm doing great and ready to help! How are you doing today — want to chat, "
            "ask a question, or check your latest selfie analysis?",
            "happy",
        )
    if re.search(r"\b(who are you|what is your name|what are you|who made you|who built you|what can you do)\b", q):
        mode = "Gemini AI Active" if is_gemini_configured() else "Built-In Mode + Wikipedia Knowledge Lookup"
        return (
            "I'm the **Emotion AI Assistant** built inside your Emotion-Based Selfie Analyzer!\n"
            f"Current engine: **{mode}**.\n\n"
            "I can help with:\n"
            "• Explaining your real selfie predictions & emotion history\n"
            "• Supportive conversations for all 7 facial expressions & tough situations\n"
            "• Math, unit conversions, coding/ML doubts, study tips & general knowledge lookups\n"
            "• Jokes, fun facts, daily motivation, and live date/time!",
            "general",
        )
    if re.search(r"\b(what time|current time|time now|what(?:'s| is) the time)\b", q):
        return (f"The current local server time is **{datetime.now().strftime('%I:%M %p')}**.", "doubt")
    if re.search(r"\b(today'?s date|what date|what day is it|current date)\b", q):
        return (f"Today is **{datetime.now().strftime('%A, %B %d, %Y')}**.", "doubt")
    if re.search(r"\b(tell me a joke|make me laugh|say something funny|\bjoke\b)\b", q):
        return (random.choice(_JOKES), "happy")
    if re.search(r"\b(fun fact|interesting fact|tell me a fact|something interesting)\b", q):
        return (f"Fun fact: {random.choice(_FUN_FACTS)}", "doubt")
    if re.search(r"\b(motivate me|motivation|quote|inspire me|positive quote)\b", q):
        item = random.choice(DAILY_MOTIVATIONS)
        return (f"“{item['quote']}”\n— Theme: {item['theme']}", "happy")
    conv = _try_unit_conversion(q)
    if conv is not None:
        return (conv, "doubt")
    return None


def answer_with_context(
    user_id: int,
    question: str,
    context: dict | None = None,
) -> tuple[str, dict]:
    """Backward-compatible wrapper returning `(reply_text, new_context)`."""
    reply, ctx, _meta = answer_with_meta(user_id=user_id, question=question, context=context)
    return reply, ctx


def answer_user_question(user_id: int, question: str) -> str:
    """Backward-compatible helper without session context."""
    reply, _ctx, _meta = answer_with_meta(user_id=user_id, question=question, context={})
    return reply
