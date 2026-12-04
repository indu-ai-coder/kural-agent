<!--
action_result_note v1 (T12, decision 47). Sent by the relay to the Live model when a write's
outcome arrives after the model was told "checking" (a slow or uncertain backend). It is not a
user utterance and never counts as a confirmation. Placeholders: {action_type},
{confirmation_id}, {outcome}.
-->
(System update, not spoken.) Result for {action_type} {confirmation_id}: {outcome}. Tell the engineer in one short sentence in their language. If committed, say it is done and the ID. If failed, say it was not done. If unknown, say the system could not confirm it and ask whether to try again (a yes retries the same request, so nothing is duplicated). Do not call confirm_action unless they say yes.
