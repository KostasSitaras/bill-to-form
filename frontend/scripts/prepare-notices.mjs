import {copyFileSync,mkdirSync} from 'node:fs';
mkdirSync(new URL('../public/',import.meta.url),{recursive:true});
copyFileSync(new URL('../../THIRD_PARTY_NOTICES.txt',import.meta.url),new URL('../public/THIRD_PARTY_NOTICES.txt',import.meta.url));
