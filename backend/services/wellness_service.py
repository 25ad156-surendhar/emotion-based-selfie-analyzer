"""
Wellness & Personalization service (100% local, zero external APIs).

Provides:
  - Emotion-based personalized suggestions for all 7 FER-2013 expressions
  - Non-repeating daily positive motivation quotes
  - Predefined offline music & playlist mood recommendations
"""

from __future__ import annotations

from datetime import date

PERSONALIZED_SUGGESTIONS: dict[str, list[dict[str, str]]] = {
    "sad": [
        {"title": "Try Gentle Journaling", "detail": "Write 3 honest sentences about what is weighing on you without judging yourself."},
        {"title": "Reach Out to Someone Trusted", "detail": "Send a brief message or call a supportive friend or family member."},
        {"title": "Take a Short Walk", "detail": "Step outside for 10 minutes of daylight and slow movement to clear your head."},
        {"title": "Set One Small Win", "detail": "Pick one easy, achievable task for today rather than trying to fix everything at once."},
    ],
    "fear": [
        {"title": "Slow Breathing Reset", "detail": "Try the guided 4-4-6 breathing circle to settle your nervous system before acting."},
        {"title": "Break It Into Small Steps", "detail": "Split the task you are worried about into 2–3 tiny actions you can finish first."},
        {"title": "Prepare & Plan", "detail": "Write down the single thing you can control right now and prepare only for that."},
        {"title": "Talk It Through", "detail": "Sharing worries with a mentor or trusted person often shrinks overwhelming thoughts."},
    ],
    "angry": [
        {"title": "Pause Before Responding", "detail": "Give yourself a 5-minute cooling-off break before sending a message or reacting."},
        {"title": "Relax Your Shoulders & Jaw", "detail": "Drop your shoulders, unclench your jaw, and take 5 slow deep exhales."},
        {"title": "Release Tension Safely", "detail": "Take a brisk walk, stretch, or drink cool water to lower physical tension."},
        {"title": "Name the Trigger", "detail": "Clarify what boundary or expectation felt crossed so you can communicate calmly."},
    ],
    "happy": [
        {"title": "Celebrate the Moment", "detail": "Pause and acknowledge what went well today — small wins count too."},
        {"title": "Share Your Good News", "detail": "Send a quick note to someone who supported you along the way."},
        {"title": "Capture a Positive Note", "detail": "Jot down what helped create this good mood so you can revisit it on tougher days."},
        {"title": "Keep Healthy Habits Going", "detail": "Protect your momentum with steady sleep, hydration, and focus breaks."},
    ],
    "surprise": [
        {"title": "Take a Reflective Pause", "detail": "Give yourself a minute to process unexpected news before deciding what comes next."},
        {"title": "Separate Facts From Guesses", "detail": "Focus first on what actually happened rather than imagining worst-case scenarios."},
        {"title": "Check Your Priorities", "detail": "Decide what needs attention today versus what can safely wait until tomorrow."},
        {"title": "Stay Curious", "detail": "Unexpected turns sometimes open better options once the initial shock settles."},
    ],
    "disgust": [
        {"title": "Step Away for Fresh Air", "detail": "Distance yourself from an uncomfortable environment or topic when possible."},
        {"title": "Reset Your Space", "detail": "Tidy your desk, rinse your face, or move to a quieter, cleaner room."},
        {"title": "Protect Your Boundaries", "detail": "It is okay to decline conversations or situations that feel disrespectful or draining."},
        {"title": "Debrief With Someone Safe", "detail": "If something felt unfair or upsetting, talk it through with someone you trust."},
    ],
    "neutral": [
        {"title": "Pick One Meaningful Goal", "detail": "Choose a single priority to complete in the next hour while your mind is steady."},
        {"title": "Refresh Your Focus", "detail": "Try a 25-minute deep-work block followed by a 5-minute stretch break."},
        {"title": "Enjoy a Low-Key Hobby", "detail": "Listen to music, sketch, read a few pages, or explore a topic you enjoy."},
        {"title": "Check In With Yourself", "detail": "Ask: How is my energy, hydration, and posture right now?"},
    ],
}

DAILY_MOTIVATIONS: list[dict[str, str]] = [
    {"quote": "Small steady steps beat waiting for the perfect day.", "theme": "Consistency"},
    {"quote": "You do not have to solve the whole week in one afternoon — just the next step.", "theme": "Focus"},
    {"quote": "One difficult moment or result never defines your full potential.", "theme": "Resilience"},
    {"quote": "Pausing to breathe is not falling behind; it helps you think clearly.", "theme": "Calm"},
    {"quote": "Progress grows quietly every time you show up and try again.", "theme": "Growth"},
    {"quote": "Kindness toward yourself builds stronger confidence than harsh self-criticism.", "theme": "Self-Care"},
    {"quote": "Celebrate the small wins today — they create tomorrow's momentum.", "theme": "Gratitude"},
    {"quote": "Asking for help or taking a break is a sign of wisdom, not weakness.", "theme": "Balance"},
    {"quote": "Focus on what sits within your control today; let the rest wait.", "theme": "Clarity"},
    {"quote": "Every skill you admire started as someone practicing patiently.", "theme": "Learning"},
    {"quote": "Give yourself permission to start imperfectly and improve along the way.", "theme": "Courage"},
    {"quote": "Rest, hydration, and sunlight are part of doing great work.", "theme": "Wellness"},
    {"quote": "You have handled tough days before — trust your ability to navigate this one.", "theme": "Strength"},
    {"quote": "Curiosity turns unexpected surprises into new possibilities.", "theme": "Perspective"},
]

MUSIC_RECOMMENDATIONS: dict[str, dict] = {
    "happy": {
        "mood_label": "Upbeat & Feel-Good",
        "description": "Energetic rhythms to keep positive momentum going.",
        "playlists": [
            {"title": "Morning Sunlight Acoustic", "style": "Indie Pop / Acoustic", "tempo": "110–120 BPM", "tip": "Great for starting the day or celebrating a win."},
            {"title": "Feel-Good Synth Drive", "style": "Upbeat Electronic / Funk", "tempo": "118–128 BPM", "tip": "Pairs well with workouts or creative energy."},
            {"title": "Joyful Classics Mix", "style": "Soul / Pop Favorites", "tempo": "105–122 BPM", "tip": "Share a favorite track with a friend."},
        ],
    },
    "sad": {
        "mood_label": "Warm, Gentle & Comforting",
        "description": "Soft melodies that give space to reflect without feeling heavy.",
        "playlists": [
            {"title": "Rainy Window Piano", "style": "Solo Piano / Neo-Classical", "tempo": "60–75 BPM", "tip": "Ideal while journaling or unwinding quietly."},
            {"title": "Soft Acoustic Comfort", "style": "Indie Folk / Acoustic", "tempo": "70–85 BPM", "tip": "Warm guitar tones for a gentle evening walk."},
            {"title": "Hopeful Horizons Lo-Fi", "style": "Chill Lo-Fi / Ambient", "tempo": "72–82 BPM", "tip": "Steady calm beats to slowly lift your mood."},
        ],
    },
    "fear": {
        "mood_label": "Grounding & Steady",
        "description": "Slow, predictable harmonies designed to ease tension and racing thoughts.",
        "playlists": [
            {"title": "Deep Calm Ambient Pads", "style": "Ambient / Soundscape", "tempo": "55–68 BPM", "tip": "Pair with the 4-4-6 breathing exercise."},
            {"title": "Nature & Flute Serenity", "style": "Instrumental / Nature Audio", "tempo": "60–70 BPM", "tip": "Helps lower sensory overload before exams or talks."},
            {"title": "Slow Cello Stillness", "style": "Minimal Classical", "tempo": "58–72 BPM", "tip": "Warm low tones help anchor your breathing."},
        ],
    },
    "angry": {
        "mood_label": "Decompress & Cool Down",
        "description": "Balanced instrumental grooves to release tension safely and slow your pulse.",
        "playlists": [
            {"title": "Reset & Breathe Soundscapes", "style": "Ambient / Soft Rain", "tempo": "55–65 BPM", "tip": "Listen for 5 minutes before answering tough messages."},
            {"title": "Smooth Jazz Cool-Down", "style": "Downtempo Jazz", "tempo": "75–90 BPM", "tip": "Mellow brass and upright bass soften frustration."},
            {"title": "Acoustic Unwind Sessions", "style": "Instrumental Guitar", "tempo": "70–84 BPM", "tip": "Steady strumming helps transition back to calm focus."},
        ],
    },
    "surprise": {
        "mood_label": "Clear & Reflective",
        "description": "Light, spacious instrumentals to help organize thoughts after unexpected moments.",
        "playlists": [
            {"title": "Open Sky Downtempo", "style": "Chill Electronic", "tempo": "82–96 BPM", "tip": "Great while thinking through next steps."},
            {"title": "Minimal Piano Reflections", "style": "Modern Instrumental", "tempo": "68–80 BPM", "tip": "Gives mental space without distracting lyrics."},
            {"title": "Curious Acoustic Beats", "style": "Indie Instrumental", "tempo": "90–102 BPM", "tip": "Helps pivot smoothly into problem-solving."},
        ],
    },
    "disgust": {
        "mood_label": "Clean, Fresh & Resetting",
        "description": "Crisp, uplifting textures to mentally clear away discomfort.",
        "playlists": [
            {"title": "Fresh Air Spa & Chimes", "style": "Soft Ambient / Nature", "tempo": "60–70 BPM", "tip": "Pairs well with stepping into a fresh room."},
            {"title": "Crisp Lo-Fi Refresh", "style": "Clean Lo-Fi Beats", "tempo": "78–88 BPM", "tip": "Gentle rhythm for resetting your workspace."},
            {"title": "Light Bossa Nova Breeze", "style": "Bossa Nova / Jazz", "tempo": "88–100 BPM", "tip": "Light, breezy melodies to shift your headspace."},
        ],
    },
    "neutral": {
        "mood_label": "Steady Focus & Flow",
        "description": "Balanced rhythms for productive study, coding, reading, or daily routines.",
        "playlists": [
            {"title": "Deep Focus Lo-Fi Study", "style": "Lo-Fi Hip-Hop / Beats", "tempo": "80–92 BPM", "tip": "Zero distracting vocals for 25–45 min focus blocks."},
            {"title": "Ambient Coding Flow", "style": "Soft Synth / Chillwave", "tempo": "88–104 BPM", "tip": "Maintains gentle momentum on everyday tasks."},
            {"title": "Coffeehouse Acoustic Mix", "style": "Acoustic / Folk Pop", "tempo": "90–108 BPM", "tip": "Easy background music for planning your day."},
        ],
    },
}


def get_suggestions_for_emotion(emotion: str | None) -> list[dict[str, str]]:
    slug = (emotion or "neutral").strip().lower()
    return list(PERSONALIZED_SUGGESTIONS.get(slug, PERSONALIZED_SUGGESTIONS["neutral"]))


def get_music_for_emotion(emotion: str | None) -> dict:
    slug = (emotion or "neutral").strip().lower()
    if slug not in MUSIC_RECOMMENDATIONS:
        slug = "neutral"
    payload = dict(MUSIC_RECOMMENDATIONS[slug])
    payload["emotion"] = slug
    payload["emotion_label"] = slug.capitalize()
    return payload


def get_daily_motivation(user_id: int = 0) -> dict:
    """Return a deterministic non-repeating daily quote rotated by day + user."""
    day_index = date.today().toordinal()
    idx = (day_index + int(user_id or 0)) % len(DAILY_MOTIVATIONS)
    selected = dict(DAILY_MOTIVATIONS[idx])
    selected["index"] = idx
    return selected


def get_all_motivations() -> list[dict[str, str]]:
    return list(DAILY_MOTIVATIONS)
