// H05 visual integration port. Not imported by the offline DEMO.
// Transport is supplied by H00 from the existing, authenticated same-origin H05 implementation.
// No session construction, credentials, storage, headers, or authority are synthesized here.
export const H05_ACCOUNT_PREFIX = '/api/ama/v1/account';
export const H05_AUTH_UI = '/ama/h05/index.html';
export const H05_AUTH_ROUTES = Object.freeze({
  signup:'/v1/auth/signup',verify:'/v1/auth/verify-email',login:'/v1/auth/login',
  me:'/v1/auth/me',resetRequest:'/v1/auth/reset-request',
  resetConfirm:'/v1/auth/reset-confirm',logout:'/v1/auth/logout'
});
const allowed = Object.freeze(['profile','carts','orders','wishes','rfqs','security','addresses','support','help']);
export function createH05ReadPort(api) {
  if (typeof api !== 'function') throw new TypeError('Existing H05 authenticated transport required');
  return Object.freeze({
    async identity() {
      // Server decides identity; never accept a DEMO ID as a principal.
      await api(H05_AUTH_ROUTES.me);
      return api(H05_ACCOUNT_PREFIX+'/principal');
    },
    read(view) {
      if (!allowed.includes(view)) throw new RangeError('Unknown account read view');
      return api(H05_ACCOUNT_PREFIX+'/'+view);
    },
    order(identifier) {
      if (typeof identifier !== 'string' || !identifier) throw new TypeError('Order identifier required');
      return api(H05_ACCOUNT_PREFIX+'/orders/'+encodeURIComponent(identifier));
    }
  });
}
