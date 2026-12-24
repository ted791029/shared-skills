/* 第 {{part_number}} 段：{{part_title}} */
scene({bg: '{{start_background}}', run() {
  /* 遇到問題 */
  {{objects_and_moves_for_the_problem}}
  /* 停下來想 */
  const z = think({{think_line_index}}, [['{{question_line}}', '{{words_in_the_narration}}']], `{{art_beside_the_question}}`);
  /* 加進一樣新東西 */
  {{objects_and_moves_for_the_new_thing}}
}, tail: {{seconds_after_the_last_sentence}}});
