Write one realistic document that a teacher or lecturer would hand out: a worksheet, or an assignment brief if the layout below describes one. It will be used to test software that reads such documents, so it has to look like a real handout, not like an example made for a program.

Subject: {{subject}}
Level: {{level}}

Layout: {{template}}
Number of sections: {{sections}}
How items are numbered: {{numbering}}

The tasks on the worksheet must include these kinds, spread across the sheet:
{{task_types}}

{{hard_cases}}

{{answers}}

Format rules:
- Plain text only. No Markdown: no "#" headings, no "**bold**", no "|" table borders, no code fences.
- A table is one row per line, with the cells separated by a single TAB character. Give every table a header row.
- Put each section heading on its own line.
- Keep each task or instruction on one line unless it is a list.
- Use concrete, specific content from the subject (real terms, numbers, scenarios). Do not write placeholder text such as "Question about topic X".
- Do not mention this prompt, the software, or who the worksheet is for.

Return only the worksheet text, with nothing before or after it.
