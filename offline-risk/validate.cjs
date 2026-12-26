'use strict';
// Load the same trusted, packaged calculation/validation routines as the UI.
// Submitted records are parsed as data only, never interpolated into source.
const fs = require('node:fs'), vm = require('node:vm'), path = require('node:path');
const checks = {
  portfolio: ['capital-multi-portfolio.js', 'mpValidate(record)'],
  ledger: ['capital-ledger.js', 'validate(record)'],
  fx: ['capital-multi-currency.js', 'fxValidate(record)'],
  risks: ['risk-improvement.js', 'readState(record)']
};
try {
  const [file, check] = checks[process.argv[2]];
  const record = JSON.parse(fs.readFileSync(0, 'utf8'));
  const source = fs.readFileSync(path.resolve(__dirname, '..', 'dist', file), 'utf8');
  vm.runInNewContext(source + '\n;' + check, {record}, {timeout: 7000,filename:file});
} catch {
  process.exitCode = 1;
}
