# Review sample

Tick each box that holds. See the checklist in data_gen/README.md.

## 07-train-005.0 (biology, direct, train)

```
Shared instruction: For each situation, name the problem and give one way to fix or reduce it.
Step:
[1] Situation: A potted plant is kept in a dark cupboard for two weeks and its new leaves come out pale yellow.
```

`{"title": "Diagnose the pale cupboard plant", "done_when": "you've named the problem and written one fix.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 01-train-016.1 (databases, direct, train)

```
Step:
[1] A cross join combines a table of 15 rows with a table of 12 rows.
[2] Calculate the number of rows produced.
```

`{"title": "Size the two-table cross join", "done_when": "you've written the row count with your working shown.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 09-train-021.0 (Python programming, direct, train)

```
Step:
[1] The built-in function that tells you the data type of a value is ________().
```

`{"title": "Complete the type-checking function name", "done_when": "you've filled the blank with one function name.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## w0073#roles (geography, numbered_paren, train)

```
t by its heading alone.

Return only the JSON object.

Opening lines: GEOG 1203 Field Methods in Physical Geography
Sections:
[1] "Worksheet 5: Planning the Beach Profile Survey at Tarren Bay" (1 lines): Complete this sheet before the field day. Bring it with you; your group will be asked to talk through it at the briefing.
[2] "Field Site" (7 lines, 3 numbered): Tarren Bay is a shingle beach about 600 m long, backed along its western half by a soft clay cliff roughly 12 m high. The ...
[3] "Reference Notes" (18 lines, 6 numbered): 4) Choose either systematic or random sampling for placing six transects along the 600 m beach and justify your choice in one sentence. Answer: 5) ...
[4] "Safety on the Day" (7 lines, 3 numbered): High water on the survey day is at 15:40 and the western half of the beach is cut off for about ninety minutes either side ...
```

`{"doc_type": "worksheet", "roles": ["overview", "deliverable", "deliverable", "deliverable"]}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## w0117#roles (physics (mechanics), brief_prose_deadline, train)

```
t by its heading alone.

Return only the JSON object.

Opening lines: Physics Year 12: Mechanics / Trolley on a Ramp Investigation
Sections:
[1] "Assignment Brief" (1 lines): This investigation counts for 20% of your Mechanics unit grade and is carried out in pairs; a group of three is allowed only if the ...
[2] "Overview" (1 lines): A trolley released from rest on a smooth ramp should accelerate at g sin(theta), where theta is the angle of the ramp to the horizontal. ...
[3] "Your Tasks" (7 lines, 6 bullets): The report is made up of the following items. Each bullet is one thing to produce. - A labelled diagram of the apparatus showing the ...
[4] "Pre-Lab Questions" (13 lines, 6 numbered): Answer these on this sheet and show them to your teacher before you collect any equipment. 1. Define acceleration in one line. Answer: 2. State ...
[5] "Marking Scheme" (7 lines, table with columns Criterion | Marks | What we look for; 6 rows): Apparatus and method | 6 | Clear diagram; release from rest at the same point every time; repeats taken
[6] "Background Reading" (1 lines): Chapter 4 of the textbook, sections 4.3 to 4.5, covers motion on an inclined plane and resolving forces. Along with the report, each pair also ...
[7] "How to Hand In" (1 lines): Submit one report per pair as a single PDF, uploaded to the Mechanics Investigation folder on the school learning platform by either partner. Name the ...
```

`{"doc_type": "brief", "roles": ["overview", "overview", "deliverable", "deliverable", "criteria", "deliverable", "submission"]}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 11-test-019.3 (economics, direct, test)

```
Titles already used: Find the change in cost; Convert the change to a percentage
Step:
[1] Finally, divide the percentage increase by four to estimate the yearly rate.
```

`{"title": "Estimate the yearly inflation rate", "done_when": "you've written the yearly rate with your working shown.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## w0083n#roles (statistics, numbered_paren, train)

```
t by its heading alone.

Return only the JSON object.

Opening lines: STAT 1004 Introductory Statistics
Sections:
[1] "Week 9 Problem Sheet: Confidence Intervals and One-Sample Tests" (1 lines): ANSWER KEY (tutors' copy)
[2] "Section 1: Calculations" (17 lines, 2 bullets): Show every step. Give final answers to two decimal places unless told otherwise. Q1 Nine students were asked how long their journey to campus took ...
[3] "Section 2: Checking your interpretations" (10 lines, table with columns What is being interpreted | Strong wording | Weak wording | Tutor comment; 5 rows): Students compare each sentence they wrote in Q1 and Q2 with the table below. The final column gives the comment tutors should make when the ...
```

`{"doc_type": "worksheet", "roles": ["overview", "deliverable", "deliverable"]}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 08-train-019.3 (physics (mechanics), direct, train)

```
Titles already used: Find the momentum before impact; Find the joined trolleys' speed
Step:
[1] Finally, calculate the kinetic energy lost in the collision.
```

`{"title": "Find the kinetic energy lost", "done_when": "you've written the energy lost with its unit and your working shown.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## w0092#roles (databases, q_style, train)

```
t by its heading alone.

Return only the JSON object.

Opening lines: Year 12 Computer Science
Sections:
[1] "Databases Worksheet 7: SQL and Table Design (Teacher Answer Key)" (4 lines): Scenario: Hillcrest School library keeps its records in a relational database with three tables. Book(BookID, Title, Author, Genre, CopiesOwned) Member(MemberID, FirstName, Surname, YearGroup) Loan(LoanID, BookID, ...
[2] "Section A: Correcting SQL (10 min)" (1 lines): Q1 Each query below contains one error. Rewrite it so that it runs correctly.
[3] "(a) SELECT Title, Author FROM Book WHERE Genre = Fantasy;" (6 lines): Answer: SELECT Title, Author FROM Book WHERE Genre = 'Fantasy'; Text values must be in quotes, otherwise Fantasy is read as a column name. (b) ...
[4] "UPDATE Book SET CopiesOwned = CopiesOwned + 2;" (1 lines): Answer: UPDATE Book SET CopiesOwned = CopiesOwned + 2 WHERE BookID = 114; Without a WHERE clause every row in Book is updated.
[5] "Section B: Spotting Risks (15 min)" (9 lines): Question 3 For each situation, say what is wrong or risky and how you would fix or reduce it. (a) The Loan table stores the ...
[6] "Section C: Extended Query" (5 lines): Q5: Write a single SQL query that the librarian can run to list overdue loans. The query must show each member's first name and surname, ...
```

`{"doc_type": "worksheet", "roles": ["reference", "deliverable", "deliverable", "deliverable", "deliverable", "deliverable"]}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## w0074n#roles (statistics, brief_lab_report, test)

```
t by its heading alone.

Return only the JSON object.

Sections:
[1] "STAT 3306 Computational Statistics" (2 lines): Lab 4 Report Brief: Do Confidence Intervals Deliver the Coverage They Promise? This lab runs in the Week 7 computing session. The individual report based ...
[2] "Aims" (3 lines): To estimate by simulation the actual coverage of three nominal 95% confidence intervals for a population mean when the data are skewed. To compare the ...
[3] "Equipment" (4 lines): A lab workstation or your own laptop with R version 4.2 or later. The boot package, installed from CRAN. The starter script lab4_starter.R from the ...
[4] "Procedure" (8 lines, 6 numbered, 2 bullets): 1. Open lab4_starter.R and set the seed with set.seed() using the last four digits of your student ID. 2. Write code that draws a sample ...
[5] "What Your Report Must Include" (14 lines, 2 bullets, table with columns Element | Weak report | Strong report; 5 rows): (a) An introduction of 150 to 200 words stating the question the simulation answers and why skewness might cause a nominal 95% interval to undercover. ...
[6] "How Reports Are Graded" (3 lines): An excellent report (70 and above) states the simulation design completely, reports every coverage estimate with its Monte Carlo standard error, and uses those standard ...
[7] "Formatting and Submission" (5 lines): Maximum length is four A4 pages excluding the code appendix, in 11 point type with margins of at least 2 cm. Tables and figures must ...
```

`{"doc_type": "brief", "roles": ["overview", "overview", "overview", "process", "deliverable", "criteria", "submission"]}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 03-train-011.1 (operating systems, direct, train)

```
Step:
[1] Sketch the layers between a user application and the hardware, labelling at least four.
```

`{"title": "Sketch the system layers", "done_when": "you've drawn the layers in order with at least four labelled.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## w0056#roles (chemistry lab reports, sections_with_tables, train)

```
t by its heading alone.

Return only the JSON object.

Sections:
[1] "CHEM1011 Laboratory Skills" (1 lines): Report Preparation Sheet for Experiment 4: Standardisation of Sodium Hydroxide
[2] "S0 Requirements" (2 lines): Solid sodium hydroxide absorbs water and carbon dioxide from the air, so a solution cannot be made to an exact concentration by weighing the pellets. ...
[3] "S1 Titration calculations" (8 lines, table with columns Run | Mass of KHP (g) | Initial burette reading (mL) | Final burette reading (mL) | NaOH concentration (mol/L); 4 rows): For each run, calculate the concentration of the NaOH solution in mol/L to four significant figures, showing each step on the lines below the table. ...
[4] "S2 Reporting decisions" (7 lines, table with columns Case | Option A | Option B | Choice and one-sentence reason; 5 rows): For each case, choose option A or option B and justify the choice in one sentence.
[5] "S3 Notes" (8 lines, table with columns Measurement | Value | Uncertainty | Percentage uncertainty; 3 rows): For each measurement, calculate the percentage uncertainty to two significant figures, showing the division. Working: State which of the three measurements contributes most to the ...
```

`{"doc_type": "brief", "roles": ["overview", "overview", "deliverable", "deliverable", "deliverable"]}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## w0060n#roles (human-computer interaction, brief_prose_deadline, train)

```
t by its heading alone.

Return only the JSON object.

Opening lines: INFO4420 Interaction Design Studio / Assignment 1: Heuristic Evaluation of a Hospital Self
Sections:
[1] "Check-In Kiosk" (2 lines): Tutor version with model answers to the warm-up items This assignment is due at 17:00 on Friday 23 October and is worth 35% of the ...
[2] "Overview" (4 lines, table with columns Outpatient clinics at the fictional Harrowgate General | Hospital have replaced the reception desk queue with | touchscreen kiosks. Patients scan an appointment letter; 2 rows): A clickable prototype of the kiosk software, with the same 22-inch portrait screen layout as the real device, is linked from the unit page. Your ...
[3] "Your Tasks" (17 lines): The first three items are warm-ups answered individually in the week 3 studio. The rest are group work. Define Fitts's law. Model answer: The time ...
[4] "Marking Scheme" (7 lines, table with columns Criterion | Marks | What we look for; 5 rows): Marks are out of 100. The individual warm-up items are not marked, but they are checked off in studio and a missing check-off reduces that ...
[5] "How to Hand In" (4 lines): Submit one PDF per group through the Assignment 1 link on the INFO4420 Canvas site. The file name must be the group number followed by ...
```

`{"doc_type": "brief", "roles": ["overview", "overview", "deliverable", "criteria", "submission"]}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## w0046#roles (human-computer interaction, brief_essay_rubric, val)

```
t by its heading alone.

Return only the JSON object.

Opening lines: Year 12 Digital Design
Sections:
[1] "Essay Assignment 2: Touchscreens in Cars" (1 lines): Teacher copy with model answers to the planning questions
[2] "Essay Question" (1 lines): Many new cars have replaced physical buttons and dials with a single central touchscreen. Manufacturers say this is cleaner, cheaper and easier to update. Critics ...
[3] "Requirements" (6 lines): Length: 900 to 1,100 words, not counting the reference list. Sources: at least four, of which at least one must be a book or journal ...
[4] "Planning Questions" (12 lines): Complete these in the planning lesson. They are not marked, but your plan will be checked before you start the draft. Q1 Study the handout ...
[5] "Grading Rubric" (6 lines, table with columns Criterion | Excellent | Good | Needs Work; 5 rows): Thesis and argument | A clear, arguable position held throughout and qualified where the evidence is mixed | A clear position, but some paragraphs describe ...
[6] "Example Thesis Statements" (5 lines): These are for reference only. Do not copy them. Strong: "Although touchscreens reduce clutter, they make cars less safe for any task performed while moving, ...
[7] "Before You Submit" (6 lines): The word count is between 900 and 1,100 and is written at the end of the essay. The thesis appears in the first paragraph and ...
```

`{"doc_type": "brief", "roles": ["overview", "deliverable", "submission", "deliverable", "criteria", "reference", "submission"]}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 10-train-019.1 (geography, direct, train)

```
Step:
[1] A country has 30 births and 10 deaths per 1,000 people each year.
[2] Calculate the natural increase per 1,000 people.
```

`{"title": "Find natural increase per 1,000", "done_when": "you've written the figure with your working shown.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## w0114#roles (human-computer interaction, instruction_then_table, train)

```
t by its heading alone.

Return only the JSON object.

Opening lines: Computing, Year 11: Human-Computer Interaction / Worksheet 9: Fixing the Riverside Tram Ticket Machine
Sections:
[1] "About This Sheet" (1 lines): Last term a group of Year 13 students tested the touchscreen ticket machine at Riverside tram stop with 12 passengers. Only 7 of the 12 ...
[2] "Part A: Find the Problems (15 min)" (12 lines, table with columns Screen element | What the testers saw | Heuristic broken | Your fix; 6 rows): The table lists six things the testers saw. For each one, write the name of the heuristic that is broken in the third column and ...
[3] "Part B: Rewrite the Messages (15 min)" (7 lines, table with columns Message shown on the machine | Your rewritten message; 5 rows): The machine's error messages were written by engineers. Rewrite each one so that it says what went wrong in plain words and tells the passenger ...
[4] "Part C: Short Questions" (13 lines): Define affordance. Answer: Name two accessibility features. Answer: State one advantage of icons. Answer: Sketch the new start screen. A passenger using a wheelchair cannot ...
```

`{"doc_type": "worksheet", "roles": ["overview", "deliverable", "deliverable", "deliverable"]}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 04-train-015.1 (essay writing, direct, train)

```
Step:
[1] Write a two-sentence introduction on the topic of school uniforms, ending with your thesis.
```

`{"title": "Write the uniform introduction", "done_when": "you've written two sentences that end with your thesis.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## w0070n#roles (geography, free_text_prompts, train)

```
t by its heading alone.

Return only the JSON object.

Opening lines: Year 12 Geography
Sections:
[1] "Rivers and Flood Risk: Thinking and Writing Sheet" (2 lines): Name: ____________________ Date: ____________ Finish each sentence starter in your own words, and answer the longer prompts in full sentences. Use the space under each ...
[2] "Part A: Quick recall" (7 lines, 6 numbered): 1. The area of land drained by a river and its tributaries is called... 2. The point where two rivers join is known as... 3. ...
[3] "Part B: Working it out" (5 lines, 5 numbered): 7. A river channel is 6.0 m wide and has a mean depth of 0.8 m. The mean velocity of the water is 0.45 m ...
[4] "Part C: Explaining and arguing" (5 lines, 5 numbered): 12. Urbanisation tends to shorten lag time because... 13. A hydrograph for a small upland basin with steep slopes and impermeable rock would look "flashy" ...
```

`{"doc_type": "worksheet", "roles": ["overview", "deliverable", "deliverable", "deliverable"]}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 12-test-007.1 (history source analysis, direct, test)

```
Step:
[1] Write one sentence stating the main message of a 1914 recruitment poster.
```

`{"title": "State the poster's main message", "done_when": "you've written one sentence about what a recruitment poster urges.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 10-train-023.0 (geography, direct, train)

```
Step:
[1] State what GDP stands for.
[2] Then state what HDI stands for.
```

`{"title": "Expand two development acronyms", "done_when": "you've written the full name of both acronyms.", "needs_split": true, "split_points": [2]}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## w0094#roles (Python programming, instruction_inside_table, train)

```
t by its heading alone.

Return only the JSON object.

Opening lines: CS1010 Introduction to Programming with Python
Sections:
[1] "Tutorial Sheet 4: Sequences, Mutability and Slicing" (1 lines): Week 5. Bring this sheet to your tutorial. It is not collected or marked.
[2] "Section 1: Read This First" (5 lines): Read the notes below carefully before your tutorial. There is nothing to write in this section. A list is a mutable sequence: after it is ...
[3] "Section 2: Predict the Output" (15 lines, table with columns (a) | nums[1:4]; 9 rows): Every row of the table uses these three definitions, which are run afresh before each expression. nums = [4, 8, 15, 16, 23, 42] word ...
[4] "Section 3: One-Line Answers" (18 lines): Answer each question in a single line. (a) What does the word "mutable" mean when applied to a Python object? Answer: (b) Which built-in function ...
```

`{"doc_type": "worksheet", "roles": ["overview", "reference", "deliverable", "deliverable"]}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 12-test-017.0 (history source analysis, direct, test)

```
Step:
[1] Weak evaluation: "This source is good because it is old."
[2] Rewrite it so that it judges the source by its origin, purpose and audience.
```

`{"title": "Rewrite the weak source evaluation", "done_when": "you've written one evaluation that covers all three criteria.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 00-train-014.0 (human-computer interaction, direct, train)

```
Step:
[1] Correct this working.
[2] Hick's law: T = b × log2(n + 1), with b = 0.2 s and n = 7 menu items.
[3] Student's answer: T = 0.2 × 7 = 1.4 s.
```

`{"title": "Repair the menu selection time working", "done_when": "you've written the corrected working with a new final time in seconds.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 03-train-021.0 (operating systems, direct, train)

```
Step:
[1] Rewrite the shell command rm -rf * so that it asks for confirmation before each deletion.
[2] Then rewrite chmod 777 notes.txt so that only the owner can write to the file.
```

`{"title": "Make two commands safer", "done_when": "you've rewritten both commands.", "needs_split": true, "split_points": [2]}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## w0099#roles (calculus, q_style, train)

```
t by its heading alone.

Return only the JSON object.

Opening lines: MATH1011 Calculus I / Tutorial Worksheet 6: Differentiation Rules and Their Misuse
Sections:
[1] "Part A: Calculations" (13 lines): Show every step. An answer with no working earns no credit, even if it is correct. Q1 Differentiate f(x) = (3x^2 + 1)^4, showing where ...
[2] "Part B: Find the Error" (18 lines): Each line of working below was taken from a past script and contains a mistake. Say what is wrong and write the correct result. Q7 ...
[3] "Notes" (4 lines, 3 bullets): Bring the following to the Week 8 tutorial on Tuesday 3 November and give them to your tutor at the start of the hour. - ...
[4] "About This Worksheet" (1 lines): Tutorial worksheets together make up 5% of the MATH1011 mark, and the credit is for a genuine attempt, not for correct answers. Worksheet 6 covers ...
```

`{"doc_type": "worksheet", "roles": ["deliverable", "deliverable", "deliverable", "overview"]}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 09-train-023.0 (Python programming, direct, train)

```
Step:
[1] Rewrite this code so that it uses a for loop instead of repeating the line: print("Hi")
[2] print("Hi")
[3] print("Hi")
```

`{"title": "Replace repetition with a loop", "done_when": "you've written a loop that produces the same output.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## w0075#roles (calculus, assignment_brief, train)

```
t by its heading alone.

Return only the JSON object.

Opening lines: Mathematics Extension: Year 12 Calculus / Team Project: The Minimum-Material Can / Duration: Three ...
Metadata labels: Due, Weight, Format, Graded On, Team Size
Sections:
[1] "Why This Project Exists" (1 lines): Optimisation is the part of differential calculus most used outside school, and it is the part where marks are most often lost through poor explanation ...
[2] "1. Model and Derivation" under "Required Components" (4 lines): A written derivation of the radius and height that minimise the surface area of a closed cylinder of volume 330 cm3. The derivation must use ...
[3] "2. Graph and Numerical Check" under "Required Components" (3 lines): Draw a graph of S against r for r between 1 cm and 8 cm and mark the minimum point with its coordinates. The graph ...
[4] "3. Comparison With a Real Can" under "Required Components" (3 lines): Measure the radius and height of a real 330 ml drinks can and calculate its surface area. Give the percentage by which the real can's ...
[5] "4. Team Record" under "Required Components" (2 lines): A one-page log showing who did what in each of the three weeks. The log must be signed by every member of the team.
[6] "Strong and Weak Submissions" (5 lines, table with columns Component | Strong submission | Weak submission; 4 rows): Model and Derivation | Every line follows from the one before, variables are defined, and the minimum is confirmed with the second derivative | Jumps ...
[7] "Submission Checklist" (6 lines): The report is a single PDF of no more than six pages. The poster is A3, landscape, and readable from two metres. All four components ...
[8] "A1. What the Derivation Must Contain" under "Addendum: Writing Up an Optimisation Derivation" (8 lines, 7 bullets): A complete derivation for Component 1 includes: - a labelled diagram of the cylinder showing r and h - a statement of what is being ...
[9] "A2. Process" under "Addendum: Writing Up an Optimisation Derivation" (7 lines, 7 numbered): 1. Draw the diagram and define every variable in words. 2. Write the quantity to be optimised and the constraint as two separate equations. 3. ...
[10] "A3. Worked Before and After Example" under "Addendum: Writing Up an Optimisation Derivation" (5 lines): The example uses a different problem so that it cannot be copied: an open box made by cutting squares of side x from the corners ...
[11] "A4. Self-Check" under "Addendum: Writing Up an Optimisation Derivation" (5 lines): Is every variable defined before it is used? Could a classmate follow each line without asking a question? Have I shown that the stationary point ...
```

`{"doc_type": "brief", "roles": ["overview", "deliverable", "deliverable", "deliverable", "deliverable", "criteria", "submission", "deliverable", "process", "reference", "submission"]}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 03-train-019.0 (operating systems, direct, train)

```
Step:
[1] Name the page replacement policy that evicts the page unused for the longest time.
```

`{"title": "Recall the eviction policy name", "done_when": "you've written the name of one policy.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## w0071#roles (physics (mechanics), q_style, train)

```
t by its heading alone.

Return only the JSON object.

Opening lines: PHYS 1101 Mechanics I
Sections:
[1] "Tutorial Sheet 6: Forces on an Incline" (1 lines): Tutor answer key. Take g = 9.81 m s-2 throughout.
[2] "Read First" (1 lines): There is nothing to write in this part. Study this method before attempting the questions. Draw only real forces acting on it: weight, normal force, ...
[3] "Warm-Up" (8 lines): Q1 State Newton's second law. Answer: The net force on a body equals the rate of change of its momentum; for constant mass, F = ...
[4] "Incline Problems" (10 lines): Q5: A 4.0 kg block slides down a slope inclined at 30 degrees to the horizontal. The coefficient of kinetic friction is 0.20. Find the ...
[5] "Checking Your Diagrams" (9 lines, table with columns Feature | Weak diagram | Strong diagram; 6 rows): Q10 Compare your diagram for Q5 with the table and note which column each feature of yours falls in. Answer: Expect all six strong features; ...
```

`{"doc_type": "worksheet", "roles": ["overview", "reference", "deliverable", "deliverable", "deliverable"]}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 12-test-011.2 (history source analysis, direct, test)

```
Titles already used: Calculate the letter's age
Step:
[1] Then work out the age of a map dated 1648 when it was copied in 1700.
```

`{"title": "Calculate the map's age", "done_when": "you've shown the subtraction and written the age in years.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 01-train-001.0 (databases, direct, train)

```
Shared instruction: For each scenario, choose SQL or NoSQL storage and justify your choice in one sentence.
Step:
[1] Scenario: A bank records transfers between accounts that must never be left half-completed.
```

`{"title": "Pick store for bank transfers", "done_when": "you've named one storage type and written one sentence justifying it.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 05-train-025.0 (chemistry lab reports, direct, train)

```
Step:
[1] Rewrite the result "it got hot" so that it gives a measured value and unit.
[2] Then rewrite the conclusion "the hypothesis was right" so that it refers to the data.
```

`{"title": "Fix a result and a conclusion", "done_when": "you've rewritten both the result and the conclusion.", "needs_split": true, "split_points": [2]}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 10-train-019.2 (geography, direct, train)

```
Titles already used: Find natural increase per 1,000
Step:
[1] Then calculate the natural increase as a percentage.
```

`{"title": "Convert the increase to a percentage", "done_when": "you've written the percentage with your working shown.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 01-train-010.1 (databases, direct, train)

```
Step:
[1] Draw an entity-relationship diagram for a library with books, members and loans.
```

`{"title": "Draw the library ER diagram", "done_when": "you've drawn all three entities with lines showing how they connect.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 11-test-025.0 (economics, direct, test)

```
Step:
[1] Rewrite the heading "Money stuff" so that it names the topic of a report on inflation.
[2] Then rewrite the label "Number" on a y-axis so that it names the variable and its unit.
```

`{"title": "Repair a heading and axis label", "done_when": "you've rewritten both the heading and the axis label.", "needs_split": true, "split_points": [2]}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 00-train-010.1 (human-computer interaction, direct, train)

```
Step:
[1] A banking app logs users out after 60 seconds with no warning; name the problem and say how to fix it.
```

`{"title": "Fix the silent session timeout", "done_when": "you've named the logout problem and written one fix.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 12-test-023.0 (history source analysis, direct, test)

```
Step:
[1] Give one word for a source written by someone who saw the event.
```

`{"title": "Supply the missing source label", "done_when": "you've written one word.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 06-train-019.1 (statistics, direct, train)

```
Step:
[1] Heights have mean 170 cm and standard deviation 8 cm.
[2] Calculate the z-score for a height of 186 cm.
```

`{"title": "Find the first z-score", "done_when": "you've written the z-score with your working shown.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 12-test-013.1 (history source analysis, direct, test)

```
Step:
[1] Name the year the Magna Carta was sealed
```

`{"title": "Name the Magna Carta year", "done_when": "you've written one year.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible

## 02-train-013.0 (calculus, direct, train)

```
Step:
[1] Read the definition of continuity: f is continuous at a if the limit of f(x) as x approaches a equals f(a).
```

`{"title": "Absorb the continuity definition", "done_when": "you can state the definition in your own words without looking.", "needs_split": false, "split_points": []}`

- [ ] title  - [ ] done_when  - [ ] split decision  - [ ] chunk itself is sensible
