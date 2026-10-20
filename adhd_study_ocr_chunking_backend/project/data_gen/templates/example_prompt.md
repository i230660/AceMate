Write {{count}} training examples for software that turns worksheets into small steps for students with ADHD. Each step is shown alone on a screen with a title, the task text, a "Done when:" line and a timer.

Every example is ONE step as it looks after a worksheet has been cut up, with the label the software should produce for it.

Subject for all {{count}} examples: {{subject}}
Use this exact text in the "subject" field.

Spread the examples across these task types, using the name on the left in the "task_type" field:
{{task_types}}

About one example in four should ask for two or more separate outputs (needs_split true). About one in six should look like two outputs but be one (choose and justify, or diagnose and fix, in a single sentence): those are needs_split false. Vary the length: some bodies of six words or fewer, some of 60 words or more.

Each example is one JSON object with these fields:

"subject", "task_type": as above.

"shared_instruction": an instruction this step shares with its sibling steps, for example the sentence above a table of cases. Use "" when there is none, which is most of the time.

"body": the step's own text, as it would be printed on the worksheet. One step only: never put two separately numbered items ("1." and "2.", or "(a)" and "(b)" on separate lines) in one body, because the software separates those before this point. Two outputs asked for in one sentence, or in two sentences with no numbering, are exactly what a needs_split example looks like.

"answer": an object with
- "title": at most 6 words, starting with an action verb. Name what is specific to this step. Do not copy a phrase from the body and do not end with "...".
- "summary": what the step says, shorter. A short step is restated in one sentence. A long step, such as assignment guidelines, is cut down to a few sentences or "- " bullets, one requirement per bullet, with a blank line between separate topics. Keep every requirement, deliverable, deadline, word limit, file format, grading rule, restriction and submission detail, and keep separate requirements separate. Keep it an instruction to the student ("Write ...", never "The student wrote ..."). Do not invent details, do not state any number the step does not state, and do not answer the task.
- "done_when": one short line completing "Done when: ...", saying what the student will have produced. Describe the form of the finished work, never its content: the student reads this before starting, so it must not contain the answer or any part of it. Write "you've written the decimal value", not "you've written the decimal value 11". Do not start it with "Done when".
- "needs_split": true if the body asks for two or more separate outputs, otherwise false. Choosing something and giving its reason is one output. Diagnosing a problem and saying how to fix it is one output. Showing working is part of the same output.
- "split_before": if needs_split is true, a list with the first four or five words of each new part after the first, copied exactly from the body, in order. A part can only begin at the start of a line, the start of a sentence, or at "and" / "then" followed by an instruction. If needs_split is false, [].

"parts": only when needs_split is true. One object per resulting part, in order (one more than the length of split_before), each with its own "title", "summary" and "done_when" for that part alone. Every part must make sense on its own screen; if it would not, the step should not be split.

Output rules:
- One JSON object per line, {{count}} lines, nothing before or after them.
- Straight double quotes (") only, never curly quotes. Write a line break inside a body as \n.
- Use concrete, specific content from the subject. No two examples about the same thing.
- No two titles the same.

Examples of the format (from other subjects):
{{examples}}
