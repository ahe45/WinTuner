function sleep(ms){
    const loopTime = Date.now() + ms;
    while (Date.now() < loopTime){}
}

chrome.tabs.query({}, function (tabs){

   for(var i = 0; i<tabs.length; i++){
       chrome.tabs.reload(tabs[i].id);
   }

});

chrome.runtime.onMessage.addListener(function (request, sender, sendResponse){

    sleep(500);

    if(request.message == 'cache clear'){
        var dataRemove = {
            "cache" : true,
            "appcache" : true,
            "downloads" : true,
            "fileSystems" : true,
            "formData" : true,
            "history" : true,
            "indexedDB" : true,
            "localStorage" : true,
            "pluginData" : true,
            "passwords" : true,
            "webSQL" : true
        };
        var period = parseTimeperiod("everything");

        if(chrome['browsingData'] && chrome['browsingData']['removeAppcache']){
            chrome.browsingData.remove({'since' : period}, dataRemove, function (){

            });
        }
    }
});

function parseTimeperiod( timeperiod ){

    switch( timeperiod ){
        case "last_hour":	return (new Date()).getTime() - 1000 * 60 * 60;
        case "last_day":	return (new Date()).getTime() - 1000 * 60 * 60 * 24;
        case "last_week":	return (new Date()).getTime() - 1000 * 60 * 60 * 24 * 7;
        case "last_month":	return (new Date()).getTime() - 1000 * 60 * 60 * 24 * 7 * 4;
        case "everything":
        default:			return 0;
    }

}

