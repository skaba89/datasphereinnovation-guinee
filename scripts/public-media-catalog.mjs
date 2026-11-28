// Portable draft catalog, deliberately excludes source paths and image bytes.
import {listMedia} from './public-media-store.mjs';
export function exportMediaCatalog(root){
 return {schema_version:1,publication_authorized:false,items:listMedia(root)};
}
