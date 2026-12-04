// Shared page text (T16 panels live in src/ui/).

/** The "How to try" box for reviewers (sign-in and main screens). */
export const HOW_TO_TRY = {
  what: "Kural is a voice assistant for telecom field engineers: ask about fibre, Wi-Fi or DTH TV faults in Tamil, Tanglish or English, and it answers aloud with sources.",
  mic: "Press Start and allow the microphone, then speak. No microphone? Type in the text box instead.",
  samples: [
    "88107 connection-la net illa, ONT-la red light blink pannudhu → then say \"SVC-88107\"",
    "SVC-88112 Wi-Fi evening-la romba slow. Remote-a check panni fix pannunga.",
    "What should I check first when the ONT shows a red LOS light?",
  ],
  fictional: "All data is fictional: no real customers, operator or people.",
} as const;
