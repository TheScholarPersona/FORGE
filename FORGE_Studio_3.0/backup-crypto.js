// Portable encrypted backup format. Does not encrypt the live database or browser storage.
const ForgeBackupCrypto=(()=>{
 const format='forge-encrypted-backup',iterations=600000,max=30*1024*1024;
 function api(){if(!globalThis.crypto?.subtle)throw Error('WebCrypto benötigt einen sicheren Browser-Kontext (HTTPS oder localhost).');return globalThis.crypto}
 function b64(bytes){let parts=[];for(let i=0;i<bytes.length;i+=16384)parts.push(String.fromCharCode(...bytes.subarray(i,i+16384)));return btoa(parts.join(''))}
 function un64(s,n){if(typeof s!=='string'||s.length>Math.ceil(n/3)*4||s.length%4!==0||!/^[A-Za-z0-9+/]*={0,2}$/.test(s))throw Error('Ungültige Sicherungsdatei');return Uint8Array.from(atob(s),c=>c.charCodeAt(0))}
 async function key(password,salt){const c=api(),material=await c.subtle.importKey('raw',new TextEncoder().encode(password),'PBKDF2',false,['deriveKey']);return c.subtle.deriveKey({name:'PBKDF2',hash:'SHA-256',salt,iterations},material,{name:'AES-GCM',length:256},false,['encrypt','decrypt'])}
 const aad=new TextEncoder().encode('FORGE encrypted backup v1 | PBKDF2-SHA256-600000 | AES-256-GCM');
 async function encrypt(raw,password){if(typeof password!=='string'||password.length<12||password.length>1024)throw Error('Passwort: 12–1024 Zeichen erforderlich');const plain=new TextEncoder().encode(raw);if(plain.length>max)throw Error('Maximal 30 MiB unverschlüsselte Daten');const c=api(),salt=c.getRandomValues(new Uint8Array(16)),iv=c.getRandomValues(new Uint8Array(12)),k=await key(password,salt),cipher=await c.subtle.encrypt({name:'AES-GCM',iv,additionalData:aad,tagLength:128},k,plain);return {format,version:1,kdf:'PBKDF2-SHA256',iterations,algorithm:'AES-256-GCM',salt:b64(salt),iv:b64(iv),ciphertext:b64(new Uint8Array(cipher))}}
 async function decrypt(o,password){if(!o||o.format!==format||o.version!==1||o.kdf!=='PBKDF2-SHA256'||o.iterations!==iterations||o.algorithm!=='AES-256-GCM'||typeof password!=='string'||password.length>1024)throw Error('Unbekanntes Sicherungsformat');const salt=un64(o.salt,16),iv=un64(o.iv,12),data=un64(o.ciphertext,max+16);if(salt.length!==16||iv.length!==12||data.length<16||data.length>max+16)throw Error('Ungültige Sicherungsdatei');const c=api(),k=await key(password,salt);try{const p=await c.subtle.decrypt({name:'AES-GCM',iv,additionalData:aad,tagLength:128},k,data);return new TextDecoder('utf-8',{fatal:true}).decode(p)}catch{throw Error('Falsches Passwort oder beschädigte Sicherung')}}
 return {encrypt,decrypt};
})();
if(typeof module!=='undefined'&&module.exports)module.exports=ForgeBackupCrypto;
