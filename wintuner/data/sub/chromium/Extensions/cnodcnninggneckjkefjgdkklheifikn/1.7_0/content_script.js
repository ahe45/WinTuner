
try{
    document.getElementById("uplus_cacheClear").onclick=function (){
        chrome.runtime.sendMessage({message: "cache clear"});
    };
}catch (err){
    if(err.message == "Cannot set property 'onclick' of null"){

    }else{
        console.log(err.message);
    }
}




var content = document.getElementById('uplus-ExtensionCheck');
//content.innerHTML = '설치됨';
content.style.display="inline-block";

