const fs = require('fs');
const path = require('path');

function replaceInFile(filePath) {
    if (!fs.existsSync(filePath)) return;
    
    let content = fs.readFileSync(filePath, 'utf8');
    let original = content;
    
    // Replace "AI Studio" and "IA Studio" with "Pivot AI"
    content = content.replace(/AI Studio/g, 'Pivot AI');
    content = content.replace(/IA Studio/g, 'Pivot AI');
    
    if (content !== original) {
        fs.writeFileSync(filePath, content, 'utf8');
        console.log(`Updated ${filePath}`);
    }
}

const dir = 'C:/Users/soyjh/Documents/pivot-ai-studio/premiere-mcp-bridge';

// Files to check
const files = [
    path.join(dir, 'index.html'),
    path.join(dir, 'CSXS', 'manifest.xml'),
    path.join(dir, 'js', 'main.js'),
    path.join(dir, 'css', 'styles.css'),
    path.join(dir, 'package.json') // if any
];

files.forEach(replaceInFile);

console.log('Renaming completed!');
