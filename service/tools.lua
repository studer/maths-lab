register("lean_lemma","First line exact open goal name. Following lines Lean tactic body only. Replays independently and registers named lemma. Never submit a declaration.")
register("lean_scratch","Check exploratory tactics against the full goal without modifying a draft or awarding credit.")
register("draft","Use list, save, or restore ID. Save pins a snapshot. Restore returns the exact proof and feedback. Only full goal drafts become editable with lean_edit.")
