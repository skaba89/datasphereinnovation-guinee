import {readCmsAccountRegistry} from './public-cms-account-registry.mjs';
import {createCmsLoginThrottle} from './public-cms-login-throttle.mjs';
import {createCmsSessionStore} from './public-cms-session-store.mjs';
import {createCmsCsrfProtection} from './public-cms-csrf.mjs';
import {createPersistentCmsMfa} from './public-cms-mfa-composed.mjs';
import {createCmsAuthService} from './public-cms-auth-service.mjs';
import {createCmsAuthHttpHandler} from './public-cms-auth-http.mjs';
export async function createPrivateCmsAuthRuntime({accountFile,registryRoot,replayRoot,mfaKey,keyId,csrfKey,origin,clock=Date.now}){
 if(!Buffer.isBuffer(mfaKey)||!Buffer.isBuffer(csrfKey)||mfaKey.length!==32||csrfKey.length!==32||mfaKey.equals(csrfKey))throw Error('Distinct private keys required');
 const accounts=readCmsAccountRegistry(accountFile),throttle=createCmsLoginThrottle({clock}),sessions=createCmsSessionStore({clock}),csrf=createCmsCsrfProtection(csrfKey);
 const mfa=createPersistentCmsMfa({registryRoot,replayRoot,key:mfaKey,keyId,clock});
 const service=await createCmsAuthService({accounts,throttle,sessions,csrf,mfa});
 return createCmsAuthHttpHandler({service,sessions,accounts,csrf,origin});
}
