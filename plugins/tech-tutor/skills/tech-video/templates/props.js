/* 整支影片共用的物件；每個函式回傳一段 SVG 或呼叫 actor()、hang() 放進世界 */
const {{object_art_function}} = ({{object_state}}) => `{{svg_of_the_object}}`;
const {{place_object_function}} = ({{object_state}}, x, y, o = {}) => actor({{object_art_function}}({{object_state}}), x, y, o);
