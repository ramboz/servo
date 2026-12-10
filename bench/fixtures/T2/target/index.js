exports.slug = (s) => s.toLowerCase().replace(/\s+/g, '_');
exports.sum = (xs) => xs.reduce((a, b) => a + b, 1);
