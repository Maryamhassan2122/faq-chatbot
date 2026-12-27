# Chatbot evaluation summary

Questions: 130 (tuning 81 / blind 49).
Settings were chosen on the TUNING questions only (dev + test). BLIND questions were
written after the improvements and never used for tuning.

Selection rule: highest utility (correct +1, correct refusal +1, wrong answer -2, clarify/unknown 0).
Chosen settings: word weight 0.9 (char 0.1), threshold 0.30, margin 0.12.

## Results by configuration
| configuration                                   | split   |   questions |   overall_accuracy |   utility |   answer_accuracy |   incorrect_answer_pct |   unknown_detection |   missed_or_clarify_pct |   top3_retrieval |
|:------------------------------------------------|:--------|------------:|-------------------:|----------:|------------------:|-----------------------:|--------------------:|------------------------:|-----------------:|
| 1. Original parameters (0.60 / 0.30, no margin) | tuning  |          81 |               79   |      69.1 |              74.6 |                    4.9 |                94.4 |                    20.6 |             96.8 |
| 1. Original parameters (0.60 / 0.30, no margin) | blind   |          49 |               61.2 |      24.5 |              55.3 |                   18.4 |                81.8 |                    26.3 |             84.2 |
| 1. Original parameters (0.60 / 0.30, no margin) | all     |         130 |               72.3 |      52.3 |              67.3 |                   10   |                89.7 |                    22.8 |             92.1 |
| 2. + spelling correction & vocab guard          | tuning  |          81 |               85.2 |      72.8 |              82.5 |                    6.2 |                94.4 |                    11.1 |             96.8 |
| 2. + spelling correction & vocab guard          | blind   |          49 |               67.3 |      30.6 |              63.2 |                   18.4 |                81.8 |                    18.4 |             84.2 |
| 2. + spelling correction & vocab guard          | all     |         130 |               78.5 |      56.9 |              75.2 |                   10.8 |                89.7 |                    13.9 |             92.1 |
| 2b. Balanced preset (0.60 / 0.30 / margin 0.05) | tuning  |          81 |               81.5 |      74.1 |              76.2 |                    3.7 |               100   |                    19   |             96.8 |
| 2b. Balanced preset (0.60 / 0.30 / margin 0.05) | blind   |          49 |               65.3 |      49   |              60.5 |                    8.2 |                81.8 |                    34.2 |             84.2 |
| 2b. Balanced preset (0.60 / 0.30 / margin 0.05) | all     |         130 |               75.4 |      64.6 |              70.3 |                    5.4 |                93.1 |                    24.8 |             92.1 |
| 3. Tuned (0.9 / 0.30 / margin 0.12)             | tuning  |          81 |               80.2 |      80.2 |              74.6 |                    0   |               100   |                    25.4 |             96.8 |
| 3. Tuned (0.9 / 0.30 / margin 0.12)             | blind   |          49 |               63.3 |      59.2 |              52.6 |                    2   |               100   |                    44.7 |             84.2 |
| 3. Tuned (0.9 / 0.30 / margin 0.12)             | all     |         130 |               73.8 |      72.3 |              66.3 |                    0.8 |               100   |                    32.7 |             92.1 |

## Accuracy by question type (all questions)
| type         | configuration   |   n |   correct_handling_pct |
|:-------------|:----------------|----:|-----------------------:|
| exact        | original        |   6 |                  100   |
| exact        | tuned           |   6 |                  100   |
| reworded     | original        |  48 |                   66.7 |
| reworded     | tuned           |  48 |                   56.2 |
| typo         | original        |  18 |                   38.9 |
| typo         | tuned           |  18 |                   72.2 |
| roman_urdu   | original        |  29 |                   79.3 |
| roman_urdu   | tuned           |  29 |                   72.4 |
| unrelated    | original        |  16 |                   87.5 |
| unrelated    | tuned           |  16 |                  100   |
| out_of_scope | original        |  13 |                   92.3 |
| out_of_scope | tuned           |  13 |                  100   |

## Questions the final configuration got wrong or did not answer
| test_id   | split   | type       | question                                                   | expected_id   | pred   | status   |   top_score | outcome   |
|:----------|:--------|:-----------|:-----------------------------------------------------------|:--------------|:-------|:---------|------------:|:----------|
| T008      | dev     | reworded   | which papers do I need to bring when applying              | FAQ002        |        | unknown  |        0.23 | missed    |
| T013      | test    | reworded   | what if I pay my fee after the due date                    | FAQ015        |        | clarify  |        0.48 | clarify   |
| T016      | dev     | reworded   | I missed too many classes, what will happen                | FAQ024        |        | clarify  |        0.35 | clarify   |
| T017      | test    | reworded   | where can I see how many lectures I have attended          | FAQ025        |        | clarify  |        0.36 | clarify   |
| T021      | test    | reworded   | how many courses can I take in one semester                | FAQ044        |        | clarify  |        0.4  | clarify   |
| T027      | test    | reworded   | how do I get in touch with the administration              | FAQ062        |        | unknown  |        0.26 | missed    |
| T034      | dev     | typo       | how can i pya my fess                                      | FAQ013        |        | unknown  |        0.02 | missed    |
| T035      | test    | typo       | scholarhsip aplication proces                              | FAQ053        |        | clarify  |        0.59 | clarify   |
| T036      | dev     | typo       | when is the last dat for admisson                          | FAQ003        |        | unknown  |        0.29 | missed    |
| T044      | dev     | typo       | librery timmings                                           | FAQ072        |        | clarify  |        0.44 | clarify   |
| T048      | dev     | roman_urdu | Scholarship ke liye apply kaise karun?                     | FAQ053        |        | clarify  |        0.56 | clarify   |
| T052      | dev     | roman_urdu | hostel mein rehne ke liye kya karna hoga                   | FAQ068        |        | clarify  |        0.45 | clarify   |
| T056      | dev     | roman_urdu | fee wapis kese milegi                                      | FAQ017        |        | unknown  |        0.28 | missed    |
| T057      | test    | roman_urdu | student card kho gaya hai                                  | FAQ060        |        | unknown  |        0.23 | missed    |
| T060      | dev     | roman_urdu | bimari ki wajah se chutti kaise milegi                     | FAQ026        |        | unknown  |        0.19 | missed    |
| T061      | test    | roman_urdu | university ka rabta number kya hai                         | FAQ062        |        | unknown  |        0.2  | missed    |
| B001      | blind   | reworded   | what is the procedure to get enrolled in a degree program  | FAQ001        |        | clarify  |        0.34 | clarify   |
| B002      | blind   | reworded   | what certificates should I attach with my form             | FAQ002        |        | unknown  |        0.21 | missed    |
| B003      | blind   | reworded   | will I need to pass an exam to be admitted                 | FAQ004        |        | unknown  |        0.28 | missed    |
| B004      | blind   | reworded   | what are the minimum marks needed in FSc to apply          | FAQ005        |        | clarify  |        0.32 | clarify   |
| B005      | blind   | reworded   | is it possible to move to your university from another one | FAQ006        |        | unknown  |        0.01 | missed    |
| B006      | blind   | reworded   | how can I get the money back if I leave the program        | FAQ017        |        | unknown  |        0.26 | missed    |
| B008      | blind   | reworded   | how do I know my attendance percentage                     | FAQ025        | FAQ023 | answer   |        0.43 | wrong     |
| B010      | blind   | reworded   | where are my grades posted                                 | FAQ032        |        | unknown  |        0.25 | missed    |
| B011      | blind   | reworded   | what happens when I do not appear in a paper               | FAQ035        |        | unknown  |        0.27 | missed    |
| B013      | blind   | reworded   | what is the process to sign up for subjects each term      | FAQ041        |        | unknown  |        0.23 | missed    |
| B014      | blind   | reworded   | how can I withdraw from a class                            | FAQ043        |        | unknown  |        0.23 | missed    |
| B016      | blind   | reworded   | who do I report to for academic guidance                   | FAQ046        |        | clarify  |        0.37 | clarify   |
| B017      | blind   | reworded   | what funding options exist for deserving students          | FAQ052        |        | unknown  |        0.14 | missed    |
| B019      | blind   | reworded   | will my scholarship stop if my GPA drops                   | FAQ055        |        | unknown  |        0.22 | missed    |
| B020      | blind   | reworded   | does the university run buses for students                 | FAQ070        |        | unknown  |        0.22 | missed    |
| B023      | blind   | typo       | admision requirments                                       | FAQ002        |        | clarify  |        0.31 | clarify   |
| B035      | blind   | roman_urdu | scholarship kaise milti hai                                | FAQ052        |        | clarify  |        0.32 | clarify   |
| B037      | blind   | roman_urdu | university ki bus chalti hai kya                           | FAQ070        |        | unknown  |        0.26 | missed    |
