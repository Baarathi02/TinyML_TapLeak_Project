const int LED_PIN=2, MOISTURE_PIN=34;
const int WET_THRESHOLD=2200;
const bool WET_LOW=true, LED_ACTIVE_HIGH=true;
void setup(){Serial.begin(115200);pinMode(LED_PIN,OUTPUT);analogReadResolution(12);for(int i=0;i<3;i++){digitalWrite(LED_PIN,HIGH);delay(500);digitalWrite(LED_PIN,LOW);delay(500);}}
void loop(){int raw=analogRead(MOISTURE_PIN);bool wet=WET_LOW?raw<WET_THRESHOLD:raw>WET_THRESHOLD;digitalWrite(LED_PIN,(wet==LED_ACTIVE_HIGH)?HIGH:LOW);Serial.printf("ADC:%d WET:%d\n",raw,wet);delay(500);}
