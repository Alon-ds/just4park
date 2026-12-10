import { chromium } from '@playwright/test';
const browser = await chromium.launch({headless:true});
const page=await browser.newPage();
await page.goto('http://127.0.0.1:5199/login');
await page.getByRole('button',{name:'מארח 1'}).click();
await page.waitForURL('**/host');
const result=await page.evaluate(async()=>{
 const token=localStorage.getItem('j4p_token');
 const headers={Authorization:`Bearer ${token}`};
 const [inventory,mine]=await Promise.all([
  fetch('/api/marketplace/v1/listings/demo-inventory',{headers}).then(r=>r.json()),
  fetch('/api/marketplace/v1/listings/mine',{headers}).then(r=>r.json())
 ]);
 const images={};
 for(const listing of inventory){
  const response=await fetch(`/api/marketplace/v1/listings/${listing.id}/images`,{headers});
  images[listing.listing_metadata.demo_listing_id]=response.ok?await response.json():{status:response.status};
 }
 return {user:await fetch('/api/users/auth/me',{headers}).then(r=>({status:r.status})),inventory:inventory.map(l=>({id:l.id,demo_id:l.listing_metadata.demo_listing_id,host_id:l.host_id,owner:mine?.some?.(x=>x.id===l.id),metadata_image:l.listing_metadata.image_url,gallery_count:l.listing_metadata.gallery_image_urls?.length??0})),mine:mine.map(l=>({id:l.id,demo_id:l.listing_metadata.demo_listing_id})),images};
});
console.log(JSON.stringify(result,null,2));
await browser.close();
