const { writeFileSync } = require('fs');
const { generateKeyPairSync } = require('crypto');

// Generar claves RSA
const { privateKey, publicKey } = generateKeyPairSync('rsa', {
  modulusLength: 2048,
  publicKeyEncoding: { type: 'spki', format: 'pem' },
  privateKeyEncoding: { type: 'pkcs8', format: 'pem' }
});

// Guardar en Descargas
writeFileSync('C:/Users/soyjh/Downloads/certificate.pem', publicKey);
writeFileSync('C:/Users/soyjh/Downloads/private-key.pem', privateKey);

console.log('✅ Certificados creados en tu carpeta de Descargas:');
console.log('• certificate.pem (Certificado público)');
console.log('• private-key.pem (Clave privada)');