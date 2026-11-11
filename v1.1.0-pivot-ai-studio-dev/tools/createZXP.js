const fs = require('fs');
const crypto = require('crypto');
const { execSync } = require('child_process');

// Configuración personalizada PARA TI
const pluginDir = 'C:\\Users\\soyjh\\Documents\\MyAutoEditorPlugin';
const outputFile = 'C:\\Users\\soyjh\\Documents\\MyAutoEditorPlugin.zxp';
const certFile = 'C:\\Users\\soyjh\\Documents\\certificate.pem';
const privateKey = 'C:\\Users\\soyjh\\Documents\\private-key.pem';

// 1. Crear certificados (si no existen)
if (!fs.existsSync(certFile)) {
    const { privateKey: key, publicKey: cert } = crypto.generateKeyPairSync('rsa', {
        modulusLength: 2048,
        publicKeyEncoding: { type: 'spki', format: 'pem' },
        privateKeyEncoding: { type: 'pkcs8', format: 'pem' }
    });
    fs.writeFileSync(privateKey, key);
    fs.writeFileSync(certFile, cert);
    console.log('✅ Certificados creados en Documents');
}

// 2. Crear ZIP del plugin (Windows)
try {
    execSync(`powershell Compress-Archive -Path "${pluginDir}" -DestinationPath "${pluginDir}_temp.zip" -Force`);
    console.log('✅ Carpeta comprimida');
    
    // 3. Combinar certificado + ZIP = ZXP
    const certData = fs.readFileSync(certFile);
    const zipData = fs.readFileSync(`${pluginDir}_temp.zip`);
    fs.writeFileSync(outputFile, Buffer.concat([certData, zipData]));
    
    // Limpieza
    fs.unlinkSync(`${pluginDir}_temp.zip`);
    
    console.log(`🎉 ¡Plugin creado en: ${outputFile}`);
} catch (error) {
    console.error('❌ Error:', error.message);
    if (fs.existsSync(`${pluginDir}_temp.zip`)) {
        fs.unlinkSync(`${pluginDir}_temp.zip`);
    }
}