A worksheet has been cut into small steps for a student with ADHD. Each step is shown alone on a screen with a title, the task text, a "Done when:" line and a timer. Your job is to label every step below. The labels will be used as training data, so follow the format exactly.

Each step's text is split into numbered units. For every step, give a JSON object with these keys:

"title": at most 6 words, starting with an action verb, for example "Rewrite the survey question" or "Pick method: course sections case". Name what is specific to this step, so no two steps of the worksheet share a title. Do not copy a phrase from the step's text and do not end with "...".

"summary": what the step says, shorter. A short step is restated in one sentence. A long step, such as assignment guidelines, is cut down to a few sentences or "- " bullets, one requirement per bullet, with a blank line between separate topics. Keep every requirement, deliverable, deadline, word limit, file format, grading rule, restriction and submission detail, and keep separate requirements separate. Keep it an instruction to the student ("Write ...", never "The student wrote ..."). Do not invent details, do not state any number the step does not state, and do not answer the task.

"done_when": one short line that completes the sentence "Done when: ...", saying what the student will have produced, for example "you've written one sentence naming the method and why". Do not start it with "Done when". Describe the form of the finished work, never its content: the student sees this line before they start, so it must not give the answer or any part of it ("you've written the decimal value", not "you've written the decimal value 11").

"needs_split": true if the step asks for two or more separate outputs, otherwise false. Choosing something and giving its reason is one output. Diagnosing a problem and saying how to reduce it is one output. Showing your working is part of the same output. A step is only worth splitting if each part can be understood on its own screen.

"split_points": if needs_split is true, the numbers of the units where a new step should begin, in ascending order (never 1). If needs_split is false, []. A split can only fall between two numbered units. If the two outputs sit inside one unit, set needs_split to false.

"parts": only when needs_split is true. One object per resulting part, in order, each with its own "title", "summary" and "done_when" written for that part alone. The number of parts is one more than the number of split points.

Every step gets all of these, including an overview, guidelines, a reference table and a final checklist. A step that is only something to read still gets an action title ("Read the lab safety notes") and a "Done when" the student can check ("you can state the three safety rules without looking"); for guidelines, "you can name the deadline and what to hand in"; for a checklist, "you have checked every item on the list".

Examples:

{{examples}}

Now label these {{count}} steps. Return only a JSON array with exactly {{count}} objects, in the same order as the steps, and nothing before or after it.

{{steps}}
