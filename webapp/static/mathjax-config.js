// Moodle questions write inline maths as \( ... \) and display maths as $$ ... $$.
window.MathJax = {
  tex: { inlineMath: [['\\(', '\\)']], displayMath: [['$$', '$$']] },
  startup: { typeset: false },
};
