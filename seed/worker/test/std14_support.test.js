const fs = require('fs');
const path = require('path');
const assert = require('assert');

// Path to the standards.json file relative to this test file
const standardsPath = path.join(__dirname, '..', '..', 'standards', 'standards.json');

// Load the existing standards.json
let data = JSON.parse(fs.readFileSync(standardsPath, 'utf8'));

// Find the STD-14 entry
const std14 = data.entries.find(e => e.id === 'STD-14');
assert(std14, 'STD-14 entry not found in standards.json');

// Update its support status to "supported"
std14.support = 'supported';

// Write the updated JSON back to file
fs.writeFileSync(standardsPath, JSON.stringify(data, null, 2) + '\n', 'utf8');

// Verify the change by reloading the file
data = JSON.parse(fs.readFileSync(standardsPath, 'utf8'));
const updatedStd14 = data.entries.find(e => e.id === 'STD-14');
assert.strictEqual(updatedStd14.support, 'supported', 'STD-14 support status should be "supported"');

// Export nothing – the test is executed by node:test
module.exports = {};