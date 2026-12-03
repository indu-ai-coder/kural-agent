<!--
ui_decision_note v1 (T12). Sent by the relay to the Live model as a text input after the
engineer taps Confirm or Cancel on the action card, so the model can say the outcome aloud.
It is not a user utterance and never counts as a spoken confirmation (the guard already decided).
Placeholders: {decision}, {action_type}, {confirmation_id}, {outcome}.
-->
(Screen action, not spoken.) The engineer tapped {decision} for {action_type} {confirmation_id}. Guard result: {outcome}. Do not call confirm_action for it. Tell the engineer the result in one short sentence in their language; if committed, say the ID.
